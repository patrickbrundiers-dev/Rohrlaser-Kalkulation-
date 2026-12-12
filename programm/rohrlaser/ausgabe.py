"""Inhalte der Ausgaben: Angebot, Werkstattpapier (Schnittpläne), Kalkulation.

Die Funktionen liefern nur Daten (Zeilen und Summen); pdf.py setzt sie als PDF.
"""
import datetime
import re
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from pathlib import Path

from . import abruf, fracht_angebot, masstext, normprofile, rechnen, stangen_abwicklung, teilbestellung, virtuell, zukauf
from .angebot import aktiv as position_aktiv, bedingungen_text, ist_baugruppe, ist_zukaufteil, lieferzeit_text
from .stammdaten import GESCHABT, ROHR_FORMEN

ABLAGE = "Angebote"     # Ordner neben dem Programm, wenn kein Ablageordner eingestellt ist


# ------------------------------------------------------------------ Hilfen
def kaufm_runden(x, stellen=2):
    """Kaufmännisch runden (halbe Einheit von null weg)."""
    if x is None:
        return None
    q = Decimal(1).scaleb(-stellen)
    return float(Decimal(repr(float(x))).quantize(q, rounding=ROUND_HALF_UP))


def preiseinheit(preis, ab):
    """Preiseinheit eines Stückpreises (Plan „Kalkulation und Berechnung verbessern“ B3, Patrick 29.10.2026): 100
    unter 'ab' €, 1000 unter einem Zehntel davon, sonst 1 (ab leer oder 0 = immer 1). Auf den Cent gerundete
    Kleinteilpreise verlieren sonst viel (0,034 € → 0,03 € = 12 % weniger)."""
    if not isinstance(ab, (int, float)) or isinstance(ab, bool) or ab <= 0 or preis is None or preis <= 0:
        return 1
    return 1000 if preis < ab / 10 else 100 if preis < ab else 1


def aufrunden(x, stellen=2):
    """Auf die Stelle aufrunden (Cent), Gleitkommareste unter 1e-6 zählen nicht: 66,666… -> 66,67; 66,67000000001 -> 66,67.
    Für Preise, die einen Mindestpreis erreichen müssen."""
    if x is None:
        return None
    q = Decimal(1).scaleb(-stellen)
    return float(Decimal(repr(float(x))).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP).quantize(q, rounding=ROUND_CEILING))


def euro_text(x):
    """Betrag deutsch mit zwei Stellen, z. B. 1.234,50"""
    return f"{kaufm_runden(x, 2):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def zahl_kurz(x, dezimal=","):
    """Format '0.##': höchstens 2 Nachkommastellen, ohne Nullen am Ende (42,4 / 2 / 2,6)."""
    if x is None or x == "":
        return ""
    s = f"{kaufm_runden(x, 2):.2f}".rstrip("0").rstrip(".")
    return s.replace(".", dezimal)


def preis_aufteilung(z):
    """OFFER-005: Stückpreis aufgeteilt in (Material, Bearbeitung, Fracht) [€]; Material = Anteil des Materials an
    den Selbstkosten (mit Schrott, Ausschuss, Lagerzins und Zuschlag), Bearbeitung = der Rest ohne Fracht. Die Summe
    ist immer der Stückpreis. None ohne Preis oder Selbstkosten."""
    preis, fracht = _wert((z or {}).get("preis_teil")), _wert((z or {}).get("fracht_teil"))
    selbst = _wert((z or {}).get("selbst_teil"))
    if preis <= 0 or selbst <= 0:
        return None
    mat = sum(_wert(z.get(n)) for n in ("material_teil", "schrott_teil", "ausschuss_mat_teil", "lagerzins_teil",
                                        "zuschlag_material_teil"))
    rest = max(0.0, preis - fracht)
    m = round(rest * min(1.0, max(0.0, mat / selbst)), 2)
    f = round(min(fracht, preis), 2)
    return m, round(preis - m - f, 2), f


def preis_aufteilung_text(z, dezimal=","):
    """'Preisaufteilung je Stück: Material 3,12 €, Bearbeitung 7,10 €' (Fracht nur, wenn im Preis); '' ohne Werte."""
    a = preis_aufteilung(z)
    if not a:
        return ""

    def g(w):
        return f"{w:.2f}".replace(".", dezimal) + " €"
    teile = ([f"Material {g(a[0])}"] if a[0] > 0 else []) + [f"Bearbeitung {g(a[1])}"] \
        + ([f"Fracht {g(a[2])}"] if a[2] > 0 else [])
    return "Preisaufteilung je Stück: " + ", ".join(teile)


def _wert(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def _satz(v):
    return "" if v is None else str(v).strip()


def dateiname(kopf, zusatz="", mit_kunde=False):
    """'<Angebotsnummer> [<Kunde>] <Zusatz>' ohne in Dateinamen verbotene Zeichen."""
    s = str(kopf.get("nummer") or "").strip() or "Angebot"
    if mit_kunde and str(kopf.get("kunde") or "").strip():
        s += " " + str(kopf["kunde"]).strip()
    if zusatz:
        s += " " + zusatz
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", s).strip()


def ablageordner(einstellung, vorgabe):
    """Ablage: eingestellter Ordner, sonst die Vorgabe (portabel 'Angebote' neben dem Programm, installiert
    Dokumente\\Rohrlaser Angebote). Wird angelegt."""
    ordner = Path(einstellung) if einstellung else Path(vorgabe)
    ordner.mkdir(parents=True, exist_ok=True)
    return ordner


def nummern_text(nummern):
    """Stangennummern kompakt: [1, 2, 3, 7] -> '1–3, 7'."""
    teile, i = [], 0
    while i < len(nummern):
        j = i
        while j + 1 < len(nummern) and nummern[j + 1] == nummern[j] + 1:
            j += 1
        teile.append(f"{nummern[i]}–{nummern[j]}" if j > i else str(nummern[i]))
        i = j + 1
    return ", ".join(teile)


def datum_text(iso):
    try:
        return datetime.date.fromisoformat(iso).strftime("%d.%m.%Y") if iso else ""
    except ValueError:
        return str(iso)


# ------------------------------------------------------------------ Angebot
def profiltext(pid, k, dezimal=","):
    """'Rundrohr Ø42,4x2', 'Quadratrohr 40x40x3', 'Rechteckrohr 60x40x3' (einheitliche kompakte Schreibweise,
    masstext, Patrick 25.11.2026); Träger, T- und U-Profile mit
    Normbezeichnung ('IPE 200', 'HEB 160', 'UPN 100'), wenn Profil-ID oder Maße zu einem Normprofil passen; sonst die
    Profil-ID."""
    z = k.profile.get(pid)
    if not z:
        return masstext.profil(str(pid or ""))
    form = z.get("form")
    if form in ("I-/H-Träger", "T-Profil", "U-Profil"):      # Walzprofile mit Normbezeichnung (IPE, HEB, UPN, T …)
        norm = pid if normprofile.daten(pid) else normprofile.name_aus_massen(form, z.get("a"), z.get("b"), z.get("wand"))
        if norm:
            return masstext.profil(str(norm))
    a, b, wand = (zahl_kurz(z.get(n), dezimal) for n in ("a", "b", "wand"))
    return {"Rundrohr": f"Rundrohr Ø{a}x{wand}", "Quadratrohr": f"Quadratrohr {a}x{a}x{wand}",
            "Rechteckrohr": f"Rechteckrohr {a}x{b}x{wand}", "U-Profil": f"U-Profil {a}x{b}x{wand}",
            "C-Profil": f"C-Profil {a}x{b}x{wand}", "L-Profil": f"L-Profil {a}x{b}x{wand}",
            "Flachstahl": f"Flachstahl {a}x{wand}",
            "I-/H-Träger": f"I-Träger {a}x{b}x{wand}", "T-Profil": f"T-Profil {a}x{b}x{wand}"}.get(
        form, masstext.profil(str(pid)))


def rohrart_text(p, k, kopf=None):
    """Rohrart für Angebot und Werkstattpapier (Patrick 31.10.2026, Plan 7a): die im Angebot gewählte Rohrart des
    Hohlprofils bzw. „Naht innen geschabt“ aus dem Werkstoff; '' = nichts zu nennen."""
    if (k.profile.get(p.get("profil_id")) or {}).get("form") not in ROHR_FORMEN:
        return ""
    ra = rechnen.rohrart_angebot(kopf, p.get("profil_id"), p.get("werkstoff_id"))
    if ra:
        return ra
    return GESCHABT if rechnen.rohrart(p.get("werkstoff_id"), k) == GESCHABT else ""


def angebotstext(p, k, dezimal=",", zusatz=(), kopf=None):
    """Bezeichnung einer Position im Angebot, jede Angabe in einer eigenen Zeile, z. B.
    'Rechteckrohr 80 x 40 x 5\nL = 1500 mm\ninkl. Material S235 EN10219\nfeuerverzinkt\ninkl. Gewinde 4xM6\n
    inkl. Gravur'. zusatz: Zusatzarbeiten der Position aus der Kalkulation (Text im Angebot aus den Stammdaten, dazu
    der Text der Position, z. B. RAL 7016). Zukaufteile mit 'Im Angebotstext nennen' je Zeile mit Menge je Teil."""
    if ist_zukaufteil(p):
        return zukaufteil_text(p)
    if ist_baugruppe(p):
        from . import baugruppe
        return baugruppe.text_angebot(p)
    laenge = p.get("laenge")
    zeilen = [profiltext(p.get("profil_id"), k, dezimal),
              f"L = {kaufm_runden(laenge, 0):.0f} mm" if isinstance(laenge, (int, float)) else "L =  mm"]
    w = k.werkstoffe.get(p.get("werkstoff_id"))
    material = (w or {}).get("angebotstext") or str(p.get("werkstoff_id") or "")
    zeilen.append(f"Material {material} vom Kunden beigestellt" if rechnen.beigestellt(p) else "inkl. Material " + material)
    ra = rohrart_text(p, k, kopf)
    if ra:
        zeilen.append(ra if ra == GESCHABT else f"Rohr {ra}")
    ob = rechnen.oberflaeche_von(p)
    if ob:
        zeilen.append((k.oberflaechen.get(ob) or {}).get("angebotstext") or ob)
    zus = []
    if p.get("gewinde"):
        zus.append(f"Gewinde {p['gewinde']}")
    if _wert(p.get("gravur")) > 0 or rechnen.gravur_artikel(p) > 0:
        zus.append("Gravur")
    for e in zusatz or ():
        t_e = e["angebotstext"] + (f" {e['text']}" if e.get("text") else "")
        if t_e not in zus:
            zus.append(t_e)
    zeilen += ["inkl. " + z for z in zus]
    if (kopf or {}).get("_bearbeitung_text") == "ja":      # OFFER-020 (Einstellung angebotstext_bearbeitung)
        b = bearbeitung_text(p, dezimal)
        if b:
            zeilen.append(b)
    for e in zukauf.eintraege(p):        # Zukaufteile mit 'Im Angebotstext nennen': Menge je Teil und Bezeichnung
        st = e.get("stand") or {}
        name = st.get("bezeichnung") or st.get("artikelnr")
        if name and st.get("angebotstext") == "ja":
            m = _wert(e.get("menge"))
            menge = f"{kaufm_runden(m, 3):g}".replace(".", dezimal)
            zeilen.append("inkl. " + (f"{menge} {zukauf.EINHEIT_KURZ.get(st.get('einheit'), 'St')} {name}" if m else name))
    return "\n".join(masstext.text(z) for z in zeilen)      # Abmessungen kompakt, auch aus alten Bezeichnungen


def bearbeitung_text(p, dezimal=","):
    """OFFER-020 (Roadmap Kalkulation Phase 1): Bearbeitung aus den Merkmalen der Position für den Angebotstext, z. B.
    'Bearbeitung: Gehrung 45° / 30°, 6 × Bohrung, 2 × Langloch'; leer ohne Gehrung und Innenkonturen. Gravuren
    stehen schon als 'inkl. Gravur' da und fehlen hier."""
    from . import schneidweg as sw
    e = sw.lesen(p.get("technik"))
    teile = []
    w = []
    for ende in ("a", "b"):
        x = _wert((e.get(ende) or {}).get("winkel"))
        if abs(x) > 1e-9:
            w.append(f"{kaufm_runden(abs(x), 1):g}".replace(".", dezimal) + "°")
    if w:
        teile.append("Gehrung " + " / ".join(w))
    anzahl = {}
    for k_ in e.get("konturen") or ():
        art = k_.get("art")
        if not art or art in sw.GRAVUREN:
            continue
        anzahl[art] = anzahl.get(art, 0) + (int(_wert(k_.get("anzahl"))) or 1)
    teile += [f"{n} × {art}" for art, n in anzahl.items()]
    return "Bearbeitung: " + ", ".join(teile) if teile else ""


def zukaufteil_text(p):
    """Text einer Zukaufteil-Position im Angebot: Bezeichnung der Zukaufartikel (bei mehreren mit Menge je Teil),
    sonst die Bezeichnung der Position, z. B. 'Blech S235 500x300x5 mm' (Abmessungen kompakt, masstext; auch alte
    Bezeichnungen 'Blech S235 500 × 300 × 5 mm' aus der Datenbank)."""
    namen = []
    eintraege = zukauf.eintraege(p)
    for e in eintraege:
        st = e.get("stand") or {}
        name = masstext.text(st.get("bezeichnung") or st.get("artikelnr") or "")
        m = _wert(e.get("menge"))
        if len(eintraege) > 1 or m != 1:
            name = f"{kaufm_runden(m, 3):g}".replace(".", ",") + f" {zukauf.EINHEIT_KURZ.get(st.get('einheit'), 'St')} {name}"
        namen.append(name)
    return ", ".join(n for n in namen if n) or masstext.text(str(p.get("bezeichnung") or p.get("artikel") or "Zukaufteil"))


def _einruecken(vorsatz, text):
    """Satzteil im Angebot: '   2 x ' vor der ersten Zeile, Folgezeilen eingerückt unter die Bezeichnung
    (geschützte Leerzeichen, damit der PDF-Absatz sie nicht entfernt)."""
    erste, *rest = text.split("\n")
    return "\n".join(["   " + vorsatz + erste] + ["\u00a0" * round(1.5 * len(vorsatz)) + z for z in rest])


def beistellung_text(positionen, ergebnis, k, einst, dezimal=","):
    """Hinweis im Angebot, wenn der Kunde Material beistellt, mit dem Stangenbedarf aus der Optimierung, z. B.
    'Material wird vom Kunden beigestellt: 3 Stangen Quadratrohr 40 x 40 x 3, S235 EN10219, à 6.000 mm.'
    Leer ohne Kundenmaterial oder wenn die Einstellung 'beistellung_hinweis' nein ist."""
    pos = [p for p in positionen if rechnen.beigestellt(p) and position_aktiv(p) and not ist_zukaufteil(p)]
    if not pos or (einst or {}).get("beistellung_hinweis") == "nein":
        return ""
    bedarf = {}
    for s in (ergebnis or {}).get("stangen") or ():
        if s.get("beistellung"):
            schl = (s["profil"], s["werkstoff"], s.get("oberflaeche") or "", s["stange"])
            bedarf[schl] = bedarf.get(schl, 0) + 1
    if not bedarf:
        nr = ", ".join(str(p.get("pos") or p.get("artikel") or "") for p in pos)
        return f"Das Material der Pos. {nr} wird vom Kunden beigestellt."
    teile = []
    for (profil, werkstoff, ob, stange), n in bedarf.items():
        w = (k.werkstoffe.get(werkstoff) or {}).get("angebotstext") or werkstoff
        laenge = f"{kaufm_runden(stange, 0):,.0f}".replace(",", ".")
        teile.append(f"{n} {'Stange' if n == 1 else 'Stangen'} {profiltext(profil, k, dezimal)}, {w}"
                     + (f", {ob}" if ob else "") + f", à {laenge} mm")
    return "Material wird vom Kunden beigestellt: " + "; ".join(teile) + "."


def einmal_anteil(z, einst):
    """OFFER-007: Anteil Rüsten (Maschine, je Abmessung) und Programmierung am Stückpreis [€ je Teil]: Kosten mit
    Zuschlag Fertigung, im Verhältnis Stückpreis ÷ Selbstkosten hochgerechnet (Gewinn, Skonto, Rabatt wie der Rest),
    höchstens der Stückpreis. 0 für Musterteile, auf den Mindestpreis angehobene Teile und Zeilen ohne Selbstkosten."""
    if not z or z.get("muster") == "ja" or _wert(z.get("mindestpreis_teil")) > 0:
        return 0.0
    selbst, preis = _wert(z.get("selbst_teil")), _wert(z.get("preis_teil"))
    if selbst <= 0 or preis <= 0:
        return 0.0
    zf = _wert(einst.get("zuschlag_fertigung"))
    kosten = (_wert(z.get("ruesten_maschine_teil")) + _wert(z.get("ruesten_abm_teil"))) * (1 + zf) \
        + _wert(z.get("programmierung_anteil"))
    return min(max(kosten, 0.0) * preis / selbst, preis)


def einmal_abziehen(positionen, kalk_zeilen, einst):
    """OFFER-007 (Roadmap Phase 1): Rüsten und Programmierung aus den Stückpreisen nehmen (einmal_anteil).
    Ergebnis: (Kalkulationszeilen mit kleinerem preis_teil, Summe für die Zeile „einmalig“)."""
    neu, summe = [], 0.0
    for z, p in zip(kalk_zeilen, positionen):
        a = einmal_anteil(z, einst) if position_aktiv(p) else 0.0
        if a > 0:
            summe += a * _wert(z.get("stueck", p.get("stueck")))
            z = dict(z, preis_teil=_wert(z.get("preis_teil")) - a, einmal_teil=a)
        neu.append(z)
    return neu, summe


def eigene_zeilen_abziehen(kopf, positionen, kalk_zeilen, einst):
    """Beträge, die das Angebot als eigene Zeile zeigt, aus den Stückpreisen nehmen – genau wie das Angebots-PDF
    (angebot), damit CSV/ERP-Export dieselben Stückpreise hat (C-2026-008, C8-01/C8-02):
    OFFER-017 Mindermengenzuschlag (Einstellung mindermenge_zeile) und OFFER-007 Rüsten und Programmierung (Kopf
    einmal_zeile). Ergebnis: (Kalkulationszeilen mit kleinerem preis_teil, Summe Mindermenge, Summe einmalig)."""
    # OFFER-017 (Roadmap Phase 1): Anhebung auf den Mindestauftragswert als eigene Zeile statt in den Stückpreisen
    mindermenge = 0.0
    if einst.get("mindermenge_zeile") == "ja" and any(_wert((z or {}).get("mindestpreis_teil")) > 0
                                                      for z in kalk_zeilen):
        neu = []
        for z, p in zip(kalk_zeilen, positionen):
            plus = _wert((z or {}).get("mindestpreis_teil"))
            if z and plus > 0:
                if position_aktiv(p):
                    mindermenge += plus * _wert(z.get("stueck", p.get("stueck")))
                z = dict(z, preis_teil=_wert(z.get("preis_teil")) - plus, mindestpreis_teil=0.0)
            neu.append(z)
        kalk_zeilen = neu
    einmal_summe = 0.0
    if (kopf or {}).get("einmal_zeile") == "ja":       # OFFER-007: Rüsten und Programmierung als eigene Zeile
        kalk_zeilen, einmal_summe = einmal_abziehen(positionen, kalk_zeilen, einst)
    return kalk_zeilen, mindermenge, einmal_summe


def saetze_einzeln(positionen, je):
    """C-2026-008 (C8-03, Entscheidung E-03): Sätze ohne Schweißbaugruppe, deren aktive Positionen verschiedene Anzahlen
    Sätze ergeben (Stück ÷ je Satz, z. B. 4 und 12). Das Angebot zeigt ihre Teile einzeln mit eigenen Stückpreisen
    statt Satzpreis × größte Anzahl – sonst wäre die Summe höher als die Kalkulation. Das Fenster meldet den Fall
    weiter (rechnen.satz_abweichung). je: Stück je Satz einer Position (mindestens 1)."""
    anzahlen, bg = {}, set()
    for p in positionen:
        satz = _satz(p.get("satz"))
        if not satz or not position_aktiv(p):
            continue
        if ist_baugruppe(p):
            bg.add(satz)
        anzahlen.setdefault(satz, set()).add(round(_wert(p.get("stueck")) / je(p), 6))
    return {s for s, n in anzahlen.items() if len(n) > 1 and s not in bg}


def haupt_zuerst(teile):
    """ASM-002: Einzelteile einer Schweißbaugruppe mit dem Hauptbauteil (bg_haupt = ja) zuerst, sonst wie gegeben.
    teile: [(Index, Position)] oder [Position]."""
    def haupt(t):
        p = t[1] if isinstance(t, tuple) else t
        return (p or {}).get("bg_haupt") == "ja"
    return sorted(teile, key=lambda t: not haupt(t))


def schweiss_anteil(z, p, kopf, k):
    """ASM-004: Anteil von Schweißen und Arbeitsgängen der Baugruppe am Preis je Baugruppe (mit Zuschlägen, Gewinn und
    Skonto anteilig wie herkunft.bausteine), 0 ohne Zeile."""
    from . import herkunft
    if not z:
        return 0.0
    return sum(b["eur"] for b in herkunft.bausteine(z, p, kopf, k, {}) if b["baustein"].startswith("Schweißen"))


def lose_satzpreis(teile, bg, kalk_zeilen, kopf, k):
    """ASM-004 (Roadmap Phase 2): Preis je Baugruppe, wenn der Kunde die Einzelteile lose (nicht geschweißt) bestellt:
    alle Teile und Zukaufteile des Satzes, ohne Schweißen, Arbeitsgänge und Einmalkosten der Baugruppe. Nur eine
    Angabe im Angebot (zählt nicht zur Summe); Stückpreise der Einzelteile bleiben die des Angebots."""
    def je(q):
        n = _wert(q.get("je_satz"))
        return n if n >= 1 else 1
    roh = sum(_wert((kalk_zeilen[j] or {}).get("preis_teil")) * je(q) for j, q in teile)
    j, q = bg
    roh -= schweiss_anteil(kalk_zeilen[j], q, kopf, k) * je(q)
    return kaufm_runden(max(roh, 0.0), 2)


def angebot(kopf, positionen, kalk_zeilen, k, einst, staffelpreise=(), dezimal=",", ergebnis=None):
    """Inhalt des Angebots (AngebotFuellen). Ergebnis: dict mit
    zeilen [{art: teil|satz|satzteil, pos, artikel, text, menge, preis, gesamt, staffeln}], netto, mwst, brutto,
    mwst_satz, staffeln [{art, pos, satz, text, menge, bereich ('ab 10'), preis, gesamt}] (Stufen mit FEHLER fehlen;
    jede Stufe steht auch unter 'staffeln' ihrer Teil- bzw. Satzzeile, Stufen ohne passende Zeile nur hier),
    hinweise (Positionen mit Hinweis)."""
    def preis(i, pe=1):
        z = kalk_zeilen[i]
        if z and _wert(z.get("mindestpreis_teil")) > 0:      # auf Mindestpreis angehoben: aufrunden, damit die
            return aufrunden(_wert(z["preis_teil"]) * pe)      # Summe den Mindestpreis nicht unterschreitet
        return kaufm_runden(_wert(z["preis_teil"]) * pe if z else 0, 2)

    pe_ab = einst.get("preiseinheit_ab")
    kalk_zeilen, mindermenge, einmal_summe = eigene_zeilen_abziehen(kopf, positionen, kalk_zeilen, einst)
    vorbehalt = str(einst.get("vorbehalt_ungeprueft") or "").strip()
    if einst.get("angebotstext_bearbeitung") == "ja":
        kopf = dict(kopf, _bearbeitung_text="ja")

    def _vorbehalt(q):
        """OFFER-010: Text bei ungeprüften (gelben bzw. vereinfacht gemessenen) STEP-Teilen, leer = aus."""
        if not vorbehalt:
            return ""
        from . import step_pruefung
        return "\n" + vorbehalt if step_pruefung.gelb_ungeprueft(q) or step_pruefung.vereinfacht(q) else ""

    from . import zusatz_global
    darstellung = zusatz_global.darstellung(kopf, einst)

    def _zus(i):
        # Zusatzarbeiten flexibel (23.11.2026): „inkl. …“ im Text nur bei der Darstellung zusammengefasst (Vorgabe)
        if darstellung != zusatz_global.ZUSAMMEN:
            return ()
        return (kalk_zeilen[i] or {}).get("zusatzarbeiten") or ()

    def _aufstellung(i, menge, gesamt):
        """Darstellung detailliert: Aufstellung der Zusatzarbeiten unter dem Positionstext und Positionspreis."""
        if darstellung != zusatz_global.DETAIL:
            return "", []
        liste = zusatz_global.position_aufstellung(kalk_zeilen[i], menge)
        if not liste:
            return "", []
        z = ["Zusatzarbeiten:"] + [f"  {n}: {zahl_kurz(m, dezimal)} {e} × {euro_text(ep)} € = {euro_text(g)} €"
                                   for n, m, e, ep, g in liste]
        z.append(f"Positionspreis einschließlich Zusatzarbeiten: {euro_text(gesamt)} €")
        return "\n" + "\n".join(z), liste

    aufteilung = einst.get("preis_aufteilung") == "ja"

    def _aufteilung(i):
        """OFFER-005: Preisaufteilung je Stück (Material, Bearbeitung, Fracht) unter dem Text; nein = aus."""
        return "\n" + preis_aufteilung_text(kalk_zeilen[i], dezimal) if aufteilung and kalk_zeilen[i] else ""

    def je(p):
        n = _wert(p.get("je_satz"))
        return n if n >= 1 else 1

    zeilen, erledigt = [], set()
    einzeln = saetze_einzeln(positionen, je)
    muster_ein = sum(_wert((z or {}).get("muster_einmal_position")) for z in kalk_zeilen)
    muster_zeile = muster_ein > 0
    muster_pos = [p.get("pos") for i, p in enumerate(positionen) if (kalk_zeilen[i] or {}).get("muster") == "ja"]
    for i, p in enumerate(positionen):
        if not position_aktiv(p):
            continue
        satz = _satz(p.get("satz"))
        if satz in einzeln:     # C-2026-008 (C8-03): ungleiche Anzahl Sätze – Teile einzeln, nie Satzpreis × Maximum
            satz = None
        if not satz:
            # Kleinteile: Preis je 100 bzw. 1000 Stück (Plan B3); Musterteile (Preis 0) je Stück
            pe = preiseinheit(_wert((kalk_zeilen[i] or {}).get("preis_teil")), pe_ab)
            pr, menge = preis(i, pe), _wert(p.get("stueck"))
            text = angebotstext(p, k, dezimal, _zus(i), kopf) + _vorbehalt(p)
            if (kalk_zeilen[i] or {}).get("muster") != "ja":
                text += _aufteilung(i)
            if (kalk_zeilen[i] or {}).get("muster") == "ja":        # Musterteil: Preis 0 mit Vermerk
                text += "\n" + (MUSTER_VERMERK_ZEILE if muster_zeile else MUSTER_VERMERK)
            gesamt_pos = kaufm_runden(pr * menge / pe, 2)
            auf_text, auf = _aufstellung(i, menge, gesamt_pos) if (kalk_zeilen[i] or {}).get("muster") != "ja" \
                else ("", [])
            zeilen.append(dict(art="teil", pos=p.get("pos"), artikel=p.get("artikel"), text=text + auf_text,
                               bezeichnung=masstext.text(p.get("bezeichnung") or ""),
                               menge=p.get("stueck"), preis=pr, gesamt=gesamt_pos,
                               muster=(kalk_zeilen[i] or {}).get("muster") == "ja", preiseinheit=pe,
                               roh=_wert((kalk_zeilen[i] or {}).get("preis_teil")) * menge,
                               **({"zusatz_aufstellung": auf} if auf else {})))
        elif satz not in erledigt:
            erledigt.add(satz)
            teile = [(j, q) for j, q in enumerate(positionen) if _satz(q.get("satz")) == satz]
            n = max((_wert(q.get("stueck")) / je(q) for _, q in teile), default=0)
            saetze = max(1, int(n + 0.5))
            bg = next(((j, q) for j, q in teile if ist_baugruppe(q)), None)
            einmal = 0.0        # Einmalkosten der Baugruppe als eigene Zeile: nicht im Preis je Baugruppe
            if bg is not None and (kalk_zeilen[bg[0]] or {}).get("bg_einmal_preis_teil"):
                einmal = kaufm_runden(kalk_zeilen[bg[0]]["bg_einmal_preis_teil"] * _wert(bg[1].get("stueck")), 2)
            roh = sum(_wert((kalk_zeilen[j] or {}).get("preis_teil")) * je(q) for j, q in teile) - einmal / saetze
            if rechnen.neue_preisregeln(einst):    # aus ungerundeten Stückpreisen wie die Staffel (Patrick 26.10.2026)
                roh = sum(_wert((kalk_zeilen[j] or {}).get("preis_teil")) * je(q) for j, q in teile) - einmal / saetze
                mindest_satz = any(_wert((kalk_zeilen[j] or {}).get("mindestpreis_teil")) > 0 for j, _ in teile)
                satzpreis = aufrunden(roh) if mindest_satz else kaufm_runden(roh, 2)
            else:
                satzpreis = kaufm_runden(sum(preis(j) * je(q) for j, q in teile) - (einmal / saetze), 2)
            satz_muster = any((kalk_zeilen[j] or {}).get("muster") == "ja" for j, _ in teile)
            vermerk = ("\n" + (MUSTER_VERMERK_ZEILE if muster_zeile else MUSTER_VERMERK)) if satz_muster else ""
            if bg is None:
                zeilen.append(dict(art="satz", pos=None, artikel=None, satz=satz, text=satz_titel(satz) + vermerk,
                                   menge=saetze, preis=satzpreis, gesamt=kaufm_runden(satzpreis * saetze, 2),
                                   muster=satz_muster, roh=roh * saetze + einmal))
            else:               # Schweißbaugruppe: eine Zeile, Einzelteile nur mit Häkchen 'Stückliste'
                from . import baugruppe
                lose = lose_satzpreis(teile, bg, kalk_zeilen, kopf, k) if (kopf or {}).get("bg_lose") == "ja" else None
                lose_text = (f"\nAlternativ als lose Einzelteile (nicht geschweißt): {euro_text(lose)} € je Stück"
                             if lose else "")
                zeilen.append(dict(art="satz", pos=bg[1].get("pos"), artikel=bg[1].get("artikel"), satz=satz,
                                   text=baugruppe.zeile_angebot(bg[1]) + lose_text + vermerk, menge=saetze,
                                   einheit="Stk.", baugruppe=True, preis=satzpreis,
                                   gesamt=kaufm_runden(satzpreis * saetze, 2), muster=satz_muster, preis_lose=lose,
                                   roh=roh * saetze))
                if einmal:
                    zeilen.append(dict(art="einmal", pos=None, artikel=None, satz=satz, einheit="pausch.",
                                       text=f"Einmalkosten Schweißbaugruppe {satz} (Rüsten, Vorrichtungen), "
                                            "einmalig je Auftrag",
                                       menge=1, preis=einmal, gesamt=einmal, roh=einmal))
                if not baugruppe.stamm_wahl(bg[1], "stueckliste"):
                    continue
                teile = haupt_zuerst([(j, q) for j, q in teile if j != bg[0]])
            for j, q in teile:
                zeilen.append(dict(art="satzteil", pos=q.get("pos"), artikel=q.get("artikel"),
                                   bezeichnung=masstext.text(q.get("bezeichnung") or ""),
                                   text=_einruecken(f"{kaufm_runden(je(q), 0):.0f} x ",
                                                   angebotstext(q, k, dezimal, _zus(j), kopf) + _vorbehalt(q)),
                                   menge=None, preis=None, gesamt=None))
    if muster_zeile:        # Musterkosten als eigene Zeile (Patrick 28.10.2026, F1)
        betrag = kaufm_runden(muster_ein, 2)
        zeilen.append(dict(art="einmal", pos=None, artikel=None, einheit="pausch.", menge=1, preis=betrag,
                           gesamt=betrag, roh=muster_ein, text=f"Musterkosten einmalig (Pos. {_pos_text(muster_pos)}): Material, "
                                               "Programmierung und Rüsten der Muster"))
    if einmal_summe > 0:
        betrag = kaufm_runden(einmal_summe, 2)
        zeilen.append(dict(art="einmal", pos=None, artikel=None, einheit="pausch.", menge=1, preis=betrag,
                           gesamt=betrag, ruesten=True, roh=einmal_summe,
                           text="Rüsten und Programmierung, einmalig je Auftrag"
                                + ("; die Staffelpreise enthalten Rüsten und Programmierung" if staffelpreise else "")))
    if mindermenge > 0:
        mindest_wert = _wert(einst.get("mindestpreis"))
        betrag = aufrunden(mindermenge)
        zeilen.append(dict(art="einmal", pos=None, artikel=None, einheit="pausch.", menge=1, preis=betrag,
                           gesamt=betrag, mindermenge=True, roh=mindermenge,
                           text="Mindermengenzuschlag" + (f" (Mindestauftragswert {euro_text(mindest_wert)} € netto"
                                                          + (", Warenwert ohne Fracht)" if rechnen.neue_preisregeln(einst)
                                                             else ")") if mindest_wert > 0 else "")))
    # Allgemeine Zusatzarbeiten (23.11.2026): eigene Zeilen unter den Positionen, % auf die Summe der Zeilen davor
    zeilen += zusatz_global.ausgabe_zeilen(
        kopf, kaufm_runden(sum(z["gesamt"] for z in zeilen if z["gesamt"] is not None), 2), einst)
    # Fracht 2.0 (25.11.2026): Fracht und Verpackung als eigene Position (Umlage „eigene Position“)
    fr_eigen = kaufm_runden(sum(_wert(z.get("fracht_eigen_teil")) * _wert(z.get("stueck")) for z in kalk_zeilen if z), 2)
    frei_ab = _wert(einst.get("frachtfrei_ab"))
    if fr_eigen > 0 and not (frei_ab > 0 and sum(z["gesamt"] for z in zeilen if z["gesamt"] is not None) >= frei_ab):
        zeilen.append(dict(art="einmal", pos=None, artikel=None, einheit="pausch.", menge=1, preis=fr_eigen,
                           gesamt=fr_eigen, fracht_position=True, text=fracht_angebot.position_text(kopf)))
    hinweise = sum(1 for i, p in enumerate(positionen)
                   if position_aktiv(p) and kalk_zeilen[i] and kalk_zeilen[i]["hinweis"])
    netto = kaufm_runden(sum(z["gesamt"] for z in zeilen if z["gesamt"] is not None), 2)    # Summe ohne Gleitkommareste
    satz_mwst = _wert(einst.get("mwst"))
    mwst = kaufm_runden(netto * satz_mwst, 2)
    staffeln = []
    for z in staffelpreise or ():
        if z.get("preis_einheit") is None:      # Stufe mit FEHLER (z. B. Materialpreis fehlt): nicht ins Angebot
            continue
        # Rüstkosten 'separat' stehen nicht extra im Angebot: der Stufenpreis enthält sie (aufgerundet, damit
        # Menge x Preis den Stufenpreis nicht unterschreitet)
        einmalig, menge = ((z.get("preis") or {}).get("einmalig")) or 0, _wert(z["menge"]) or 1
        bg_einmal = _wert((z.get("preis") or {}).get("bg_einmalig"))   # Baugruppe: Einmalkosten als eigene Zeile
        bg_einmal += _wert((z.get("preis") or {}).get("muster_einmalig"))   # Musterkosten als eigene Zeile
        einmalig -= bg_einmal
        pe = _wert((z.get("preis") or {}).get("preiseinheit")) or 1      # Kleinteile: je 100 bzw. 1000 Stück
        if einmalig:
            pr = aufrunden((_wert(z["preis_gesamt"]) - bg_einmal) / menge * pe)
        else:
            pr = (z.get("preis") or {}).get("preis_pe") if pe > 1 else z["preis_einheit"]
        eintrag = dict(menge=z["menge"], bereich=f"ab {z['menge']:.0f}", preis=pr,
                       gesamt=kaufm_runden(pr * menge / pe + bg_einmal, 2) if einmalig else z["preis_gesamt"],
                       stufe=z.get("stufe_nr"), gemeinsam=bool(z.get("gemeinsam")), einmal=bg_einmal, preiseinheit=pe)
        if z.get("einheit") == "Satz":
            bez = z.get("bezeichnung") or ""
            staffeln.append(dict(art="satz", pos=None, satz=str(z["schluessel"]),
                                 text=satz_titel(z['schluessel']) + (f" ({bez})" if bez else ""), **eintrag))
        else:
            staffeln.append(dict(art="teil", pos=z["schluessel"], text=z.get("bezeichnung") or "", **eintrag))
    _staffeln_zuordnen(zeilen, staffeln)
    mindest = _wert(einst.get("mindestpreis"))
    gilt = any(z and _wert(z.get("mindestpreis_teil")) > 0 for z in kalk_zeilen) or any(
        _wert((z.get("preis") or {}).get("mindest_anhebung")) > 0 for z in staffelpreise or ())
    # Rundung auf Cent je Zeile (Funktionstest 29.11.2026: Kopf 784,74 €, PDF 784,86 €): Zeilen mit Preis gegen
    # ihren ungerundeten Wert; das Angebotsfenster rechnet sie in den Verkaufspreis, damit Kopf, PDF, AB und Auftrag
    # dieselbe Summe zeigen
    rundung_cent = kaufm_runden(sum(z["gesamt"] - z["roh"] for z in zeilen if z.get("roh") is not None
                                    and z["gesamt"] is not None), 2)
    for z in zeilen:
        z.pop("roh", None)
    return dict(zeilen=zeilen, netto=netto, mwst=mwst, rundung_cent=rundung_cent, brutto=kaufm_runden(netto + mwst, 2), mwst_satz=satz_mwst, staffeln=staffeln,
                hinweise=hinweise, zahlung=zahlungstext(kopf), fracht=fracht_angebot.angebotstext(kopf), anschrift=[],
                lieferzeit=lieferzeit_text(kopf), bedingungen=bedingungen_text(kopf, einst.get("bedingungen"), teilbestellung.text(einst)),
                mindestpreis=(f"Mindestauftragswert {euro_text(mindest)} € netto"
                              + (" (Warenwert ohne Fracht)." if rechnen.neue_preisregeln(einst) else ".")
                              if gilt and mindest > 0 and not mindermenge else ""),
                gueltig_tage=gueltigkeit_tage(einst, positionen, k),
                kundenreferenz=kopf.get("kundenreferenz") or "",
                muster="" if muster_zeile else muster_hinweis(kopf, einst, muster_pos,
                                                              sum(_wert((z or {}).get("muster_preis_position"))
                                                                  for z in kalk_zeilen)),
                beistellung=beistellung_text(positionen, ergebnis, k, einst, dezimal),
                rahmen=abruf.rahmentext(kopf, einst, muster=bool(muster_pos), datum=datum_text(kopf.get("datum"))))


MUSTER_VERMERK = "Muster – im Serienpreis enthalten"
MUSTER_VERMERK_ZEILE = "Muster – siehe Musterkosten einmalig"


def _pos_text(nummern):
    return ", ".join(str(int(n)) if isinstance(n, float) and n.is_integer() else str(n) for n in nummern if n not in (None, ""))


def muster_hinweis(kopf, einst, nummern, betrag):
    """Hinweis im Angebots-PDF zu Musterteilen, deren Kosten auf die Serie umgelegt sind (Patrick 28.10.2026, F6 a):
    Text der Einstellung 'muster_hinweis' mit {pos}, {betrag} (Verkaufswert der Muster netto) und {datum}
    (Angebotsdatum + 'muster_frist' Tage). Leer ohne Muster oder ohne Text."""
    vorlage = str((einst or {}).get("muster_hinweis") or "").strip()
    if not nummern or not vorlage or betrag <= 0:
        return ""
    try:
        d = datetime.date.fromisoformat(kopf.get("datum") or "")
    except ValueError:
        d = datetime.date.today()
    d += datetime.timedelta(days=int(_wert(einst.get("muster_frist"))))
    werte = dict(pos=_pos_text(nummern), betrag=euro_text(kaufm_runden(betrag, 2)), datum=d.strftime("%d.%m.%Y"))
    try:
        return vorlage.format(**werte)
    except (KeyError, IndexError, ValueError):      # Platzhalter falsch geschrieben: Text wie eingegeben
        return vorlage


def satz_titel(satz):
    """'Satz Rahmen'; ein Satzname, der schon mit 'Satz' beginnt, ohne doppeltes 'Satz Satz 0' (PDF-Prüfung 11.12.2026
    N2)."""
    t = str(satz if satz is not None else "").strip()
    return t if t.lower().startswith("satz") else f"Satz {t}".strip()


def _staffeln_zuordnen(zeilen, staffeln):
    """Staffelstufen unter ihre Angebotszeile hängen (Teil über die Pos., Satz über den Namen), aufsteigend nach
    Menge; eine Stufe mit Menge und Preis der Zeile selbst wäre doppelt und entfällt dort."""
    def schl(v):
        return str(int(v)) if isinstance(v, float) and v.is_integer() else _satz(v)

    for z in zeilen:
        z["staffeln"] = []
    teil = {schl(z["pos"]): z for z in zeilen if z["art"] == "teil" and z.get("pos") not in (None, "")}
    satz = {schl(z["satz"]): z for z in zeilen if z["art"] == "satz"}
    for st in staffeln:
        z = satz.get(schl(st["satz"])) if st["art"] == "satz" else teil.get(schl(st["pos"]))
        st["zugeordnet"] = z is not None
        if z is None or (_wert(st["menge"]) == _wert(z["menge"]) and st["preis"] == z["preis"]):
            continue
        st["baugruppe"] = bool(z.get("baugruppe"))
        z["staffeln"].append(st)
    for z in zeilen:
        z["staffeln"].sort(key=lambda st: _wert(st["menge"]))


def staffel_widersprueche(ang, toleranz=0.005):
    """Staffelpreise, die im Angebots-PDF dem Preis der Zeile widersprechen (Design-Prüfung D4): eine Stufe mit genau
    der angebotenen Menge nennt einen anderen Preis je Einheit, oder eine größere Menge kostet je Einheit mehr als die
    angebotene (kleinere Mengen dürfen teurer sein). Das passiert, wenn Stufen eigene Werte haben (z. B.
    Materialzuschlag). ang = angebot(...). Ergebnis: [Text] je betroffener Zeile."""
    out = []
    for z in ang.get("zeilen") or ():
        menge, preis, st = _wert(z.get("menge")), z.get("preis"), z.get("staffeln") or []
        if not st or not menge or not isinstance(preis, (int, float)):
            continue
        # Preiseinheit (je 100 bzw. 1000 Stück, Plan B3): auf die Preiseinheit der Zeile umrechnen
        pe = z.get("preiseinheit") or 1
        st = [dict(s, preis=s["preis"] / (s.get("preiseinheit") or 1) * pe) for s in st]
        tol = max(0.01, toleranz * preis)
        name = z.get("text") if z.get("art") == "satz" else f"Pos. {z.get('pos')}"
        einheit = "Satz" if z.get("art") == "satz" else "Stk"
        gleich = [s for s in st if abs(_wert(s["menge"]) - menge) < 1e-9]
        if gleich and abs(gleich[0]["preis"] - preis) > tol:
            s = gleich[0]
            out.append(f"{name}: {zahl_kurz(menge)} {einheit} je {euro_text(preis)} €, die Staffel „{s['bereich']}“ nennt "
                       f"{euro_text(s['preis'])} €")
            continue
        teurer = [s for s in st if _wert(s["menge"]) > menge and s["preis"] > preis + tol]
        if teurer:
            s = teurer[0]
            out.append(f"{name}: {zahl_kurz(menge)} {einheit} je {euro_text(preis)} €, die größere Menge „{s['bereich']}“ "
                       f"kostet je Einheit mehr ({euro_text(s['preis'])} €)")
    return out


def _prozent(w):
    return f"{w:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def zahlungstext(kopf):
    """Zahlungsbedingung aus dem Angebotskopf, z. B. 'Zahlung innerhalb 10 Tagen mit 2 % Skonto oder innerhalb
    30 Tagen netto.' Leer, wenn nichts eingetragen ist."""
    skonto, tage, ziel = _wert(kopf.get("skonto")), int(_wert(kopf.get("skonto_tage"))), int(_wert(kopf.get("zahlungsziel")))
    netto = f"innerhalb {ziel} Tagen netto" if ziel else "sofort netto"
    if skonto > 0 and tage:
        return f"Zahlung innerhalb {tage} Tagen mit {_prozent(skonto)} % Skonto oder {netto}."
    return f"Zahlung {netto}." if ziel else ""


def anschrift(kunde, ansprechpartner=None):
    """Anschriftzeilen eines Kunden aus dem Kundenstamm (ohne Name): Firmenzusatz, Straße, PLZ Ort, Land (außer DE)
    und „z. Hd.“ des im Angebot gewählten Ansprechpartners, sonst des Hauptansprechpartners (kunden_daten)."""
    from .kunden_daten import anschrift as kunden_anschrift
    return kunden_anschrift(kunde, ansprechpartner)


def gueltig_bis(kopf, einst, positionen=None, k=None):
    """Angebotsdatum + Gültigkeit; mit positionen und k die kürzeste Gültigkeit der Werkstoff-Kategorien
    (gueltigkeit_tage, OFFER-018)."""
    try:
        d = datetime.date.fromisoformat(kopf.get("datum") or "")
    except ValueError:
        return None
    return d + datetime.timedelta(days=gueltigkeit_tage(einst, positionen, k))


def gueltigkeit_kategorien(einst):
    """Einstellung gueltigkeit_kategorie ('Edelstahl 14; Aluminium 21') als {Kategorie: Tage}; leer = {}."""
    out = {}
    for teil in re.split(r"[;\n]", str((einst or {}).get("gueltigkeit_kategorie") or "")):
        m = re.match(r"\s*(.*?)\s*[:=]?\s*(\d+)\s*(?:Tage?)?\s*$", teil)
        if m and m.group(1):
            out[m.group(1).strip().lower()] = int(m.group(2))
    return out


def gueltigkeit_tage(einst, positionen=None, k=None):
    """Roadmap Kalkulation Phase 1, OFFER-018: Gültigkeit in Tagen. Grundwert Einstellung gueltigkeit; enthält das
    Angebot Werkstoffe einer Kategorie mit eigener, kürzerer Gültigkeit (gueltigkeit_kategorie), gilt die kürzeste.
    Längere Werte verlängern nie."""
    tage = int(_wert((einst or {}).get("gueltigkeit")))
    je = gueltigkeit_kategorien(einst)
    if not je or not positionen or k is None:
        return tage
    for p in positionen:
        if not position_aktiv(p) or rechnen.kein_laserteil(p):
            continue
        t = je.get(str(rechnen.kategorie(p.get("werkstoff_id"), k) or "").lower())
        if t is not None and t < tage:
            tage = t
    return tage


# ------------------------------------------------------------------ Werkstattpapier
def werkstatt(kopf, positionen, ergebnis, k, tabellen):
    """Materialliste und je Stangenmuster ein Block (WerkstattpapierFuellen).
    Ergebnis: dict(material=[{profil, werkstoff, stange, stangen, gewicht}],
                   muster=[{nummern, anzahl, stange (Schnittplanzeile), rest, ausnutzung, teile=[…]}],
                   zukaufteile=[{pos, artikel, bezeichnung, stueck, text}] (Zukaufteil-Positionen, nicht gelasert),
                   schweissplan, hinweise=rechnen.laser_hinweise)."""
    zk = [dict(pos=p.get("pos"), artikel=p.get("artikel"), bezeichnung=p.get("bezeichnung"), stueck=p.get("stueck"),
               text=zukaufteil_text(p)) for p in positionen if ist_zukaufteil(p) and _wert(p.get("stueck")) > 0]
    plan = schweissplan(positionen, tabellen, k)
    hinweise = rechnen.laser_hinweise(positionen, k)      # Laser-Hinweise der Werkstoffe (24.10.2026)
    # Hinweis für den Bediener je Position (Plan ArTube-Unterlagen E1)
    hinweise = hinweise + [dict(werkstoff=f"Pos. {p.get('pos')} {p.get('artikel') or ''}".strip(),
                                text=str(p["bediener"]).strip(), zeilen=[i])
                           for i, p in enumerate(positionen) if str(p.get("bediener") or "").strip()]
    # Teil wenden (G8): gewendetes Duplikat mit Ende B vorn einlegen bzw. programmieren
    hinweise = hinweise + [dict(werkstoff=f"Pos. {p.get('pos')} {p.get('artikel') or ''}".strip(),
                                text="gewendet: Ende B vorn (dasselbe Teil, um die senkrechte Achse gedreht)",
                                zeilen=[i]) for i, p in enumerate(positionen) if p.get("gewendet") == "ja"]
    # Maschine je Position (MACH-006): abweichende Maschine je Position oben als Hinweis, die Stangen tragen sie
    abw = {}
    for i, p in enumerate(positionen):
        m_ = rechnen.maschine_abweichend(p, kopf)
        if m_ and _wert(p.get("stueck")) > 0:
            abw.setdefault(m_, []).append((i, p))
    hinweise = hinweise + [dict(werkstoff=f"Maschine {m_}", zeilen=[i for i, _p in l],
                                text="läuft auf dieser Maschine (eigene Stangen): "
                                + ", ".join(f"Pos. {p.get('pos')}" for _i, p in l)) for m_, l in abw.items()]
    stege = stege_hinweise(positionen)
    if not ergebnis or not ergebnis.get("stangen"):
        return dict(material=[], muster=[], zukaufteile=zk, schweissplan=plan, hinweise=hinweise, stege=stege)
    # so, wie die Maschine lädt: zugeschnittene Lieferstangen als ihre Werkstücke (rechnen.anzeige_stangen)
    paare = rechnen.anzeige_stangen(ergebnis, rechnen.stangen_werte(ergebnis, kopf, positionen, k, tabellen))
    werte = {s["nr"]: w for s, w in paare}
    material = {}
    for s, w in paare:
        m = material.setdefault((rechnen.gruppe_der_stange(s), s["stange"]),
                                dict(profil=s["profil"], werkstoff=rechnen.material_text(s["werkstoff"], s.get("oberflaeche"))
                                     + (f" – {ra}" if (ra := rohrart_text(dict(profil_id=s["profil"],
                                                                                werkstoff_id=s["werkstoff"]), k, kopf))
                                        else "")
                                     + (" – Kundenmaterial" if s.get("beistellung") else "")
                                     + (" – MUSTER (eigener Lauf)" if s.get("muster") else "")
                                     + (f" – Maschine {s['maschine']}" if s.get("maschine") else ""),
                                     stange=s["stange"], stangen=0, gewicht=0.0))
        m["stangen"] += 1
        m["gewicht"] += _wert(w["gewicht"])
    muster = []
    profil_von = stangen_abwicklung.profil_funktion(kopf, k)
    merker = {}                 # Grundform je Position und Länge einmal für alle Stangen (Performance-Plan P7)
    for s, nummern in rechnen.stangenmuster(dict(stangen=[s for s, _ in paare])):
        w = werte[s["nr"]]
        teile = []
        for platz, t in enumerate(s["teile"], start=1):
            p = positionen[t["index"]] if 0 <= t["index"] < len(positionen) else {}
            teile.append(dict(platz=platz, pos=t["pos"], artikel=t["artikel"], bezeichnung=p.get("bezeichnung"),
                              laenge=t["laenge"], von=t["von"], bis=t["bis"], lage=t["lage"],
                              naht_text=t.get("naht_text") or "", trennung=t["trennung"],
                              kante_a=t.get("kante_a"), kante_b=t.get("kante_b"), ansicht=t.get("ansicht"),
                              drehung=t.get("drehung") or 0, drehfreigabe=t.get("drehfreigabe"), naht=t.get("naht"),
                              querschnitt=t.get("querschnitt"), material_gespart=t.get("material_gespart") or 0))
        muster.append(dict(nummern=nummern, nummern_text=nummern_text(nummern), anzahl=len(nummern), stange=s,
                           maschine=s.get("maschine") or "",
                           rest=w["rest"], ausnutzung=w["ausnutzung"], teile=teile,
                           gespart=rechnen.gehrung_gespart(s), abwicklung=_abwicklung(s, positionen, profil_von, merker)))
    return dict(material=list(material.values()), muster=muster, zukaufteile=zk, schweissplan=plan, hinweise=hinweise,
                stege=stege)


def stege_hinweise(positionen):
    """Positionen mit virtuellem Bauteil (Stege bzw. Ringe 2 mm an den Enden): [{pos, artikel, stueck, abtrennen,
    text}] für die Werkstattpapiere."""
    out = []
    for p in positionen:
        e = virtuell.technik_lesen(p)
        if e and _wert(p.get("stueck")) > 0:
            out.append(dict(pos=p.get("pos"), artikel=p.get("artikel"), stueck=p.get("stueck"),
                            abtrennen=bool(e.get("stege_abtrennen")), text=virtuell.hinweis(e, p.get("profil_id"))))
    return out


def _abwicklung(s, positionen, profil_von, merker=None):
    """Abwicklung der Stange für die Werkstattpapiere (Lantek-Idee L4, F4a) oder None, wenn sie nicht geht."""
    try:
        return stangen_abwicklung.stange(s, positionen, profil_von, merker)
    except (ValueError, KeyError, TypeError, ZeroDivisionError):
        return None


def schweissplan(positionen, tabellen, k=None):
    """Schweißplan je Schweißbaugruppe für die Werkstattpapiere (Verbesserung P2), ohne Preise: Struktur mit Mengen,
    Einzelteile mit Pos., Nahtgruppen, Arbeitsgänge in Reihenfolge, Vorrichtungen und Vorgabezeit je Baugruppe.
    Mit k: Mengen mit Bezug aus den aktuellen Einzelteilen (bg_mengen), wie im Preis."""
    from . import baugruppe, bg_mengen
    out = []
    for p in positionen:
        bg = baugruppe.lesen(p.get("baugruppe")) if ist_baugruppe(p) else None
        if not bg:
            continue
        km = baugruppe.knoten_map(bg)
        kname = (lambda kid: (km.get(kid) or {}).get("name") or "Unterbaugruppe" if kid else "Baugruppe")
        mengen = None
        if k is not None:                                 # Menge aus den Einzelteilen: aktueller Stand der Teile
            bg_mengen.anwenden(bg, positionen, k)
            mengen = bg_mengen.je_knoten(bg, positionen, k)
        r = baugruppe.rechnen(dict(p, baugruppe=baugruppe.speichern(bg)), tabellen, {},  # nur Zeiten
                              mengen=mengen)
        zeiten = {(x["art"], x["id"]): x for x in r["zeilen"]}
        struktur = [dict(name=k.get("name") or "Unterbaugruppe", menge=k.get("menge"),
                         unter=kname(k.get("parent") or ""), je_bg=baugruppe.faktor(bg, k["id"])) for k in bg["knoten"]]
        teile = [dict(pos=q.get("pos"), artikel=q.get("artikel"), bezeichnung=q.get("bezeichnung"),
                      knoten=kname(baugruppe.zuordnung(q)[1] or ""), je_knoten=q.get("je_knoten") or 1,
                      je_bg=q.get("je_satz"), stueck=q.get("stueck"))
                 for q in (positionen[j] for j in baugruppe.teile(positionen, bg["id"]))]
        naehte = [dict(nr=n.get("nr"), knoten=kname(n.get("knoten") or ""), verfahren=n.get("verfahren"),
                       nahtart=n.get("nahtart"), mass=n.get("mass"), laenge=n.get("laenge"), anzahl=n.get("anzahl"),
                       beidseitig=bool(n.get("beidseitig")), heftpunkte=n.get("heftpunkte"), lage=n.get("lage"),
                       geschweisst=n.get("geschweisst") if baugruppe.stich_anteil(n) < 1 else None,
                       zeit_min=(zeiten.get(("Naht", n.get("id"))) or {}).get("zeit_min"))
                  for n in bg["naehte"]]
        ags = [dict(name=a.get("name") or "Arbeitsgang", knoten=kname(a.get("knoten") or ""), menge=a.get("menge"),
                    zeit_min=(zeiten.get(("Arbeitsgang", a.get("id"))) or {}).get("zeit_min"),
                    ruest_min=a.get("ruest_min"), fremd=bool(a.get("fremd")),
                    vorrichtung=bool(a.get("einmal_eur")), umlage=a.get("umlage"))
               for a in bg["arbeitsgaenge"]]
        out.append(dict(pos=p.get("pos"), name=baugruppe.name(p, bg), anzahl=p.get("stueck"), stamm=bg["stamm"],
                        struktur=struktur, teile=teile, naehte=naehte, arbeitsgaenge=ags,
                        vorgabe_min=r["zeit_min"], schweiss_min=r["schweiss_min"],
                        naht_m=sum(r["naht_m"].values())))
    return out


def muster_titel(m):
    """Titel eines Stangenmusters; Stangen mit Musterteilen (eigener Lauf) sind als MUSTERTEILE gekennzeichnet."""
    return (f"Stange {m['nummern_text']}" if m["anzahl"] == 1
            else f"Stangen {m['nummern_text']}  ({m['anzahl']} Stück gleich)") + \
        ("  – MUSTERTEILE (eigener Lauf)" if (m.get("stange") or {}).get("muster") else "")
