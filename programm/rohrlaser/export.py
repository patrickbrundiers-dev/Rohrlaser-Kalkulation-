"""CSV-Export eines Angebots im Format von Patrick (23.10.2026): Angebotskopf.csv (eine Zeile je Angebot) und
Angebotspositionen.csv (eine Zeile je Position), einzeln oder zusammen als ZIP.

Format: Semikolon, UTF-8 mit BOM, Zeilenende CRLF, Dezimalpunkt ohne Tausendertrennzeichen (wie die Beispieldatei, Patrick 23.10.2026), Beträge mit 2 Stellen,
Zeiten HH:MM:SS, Datum TT.MM.JJJJ. Texte mit Semikolon, Anführungszeichen oder Zeilenumbruch stehen in
Anführungszeichen (innere Anführungszeichen verdoppelt). Werte, die es im Programm nicht gibt, bleiben leer.
Zahlenspalten enthalten nur Zahlen (das Zielprogramm liest sie als Zahl, Text dort gab 'double'-Fehler und ein leeres
Angebot, Patrick 28.10.2026): Lieferzeit = Wochen als Zahl (Freitext steht im Angebot, nicht hier), Marge Netto% und
Verschnitt ohne %-Zeichen; Schneidgas ohne tiefgestellte Ziffern (N2, O2).
Der Export liest nur: alle Werte kommen aus der Kalkulation des Angebots (rechnen.kalkulation), nichts wird
gespeichert. Die Zuordnung je Spalte steht in den Funktionen kopf_zeile und positions_zeilen.
"""
import csv
import datetime
import io
import os
import re
import tempfile
import zipfile
from pathlib import Path

from . import fracht_angebot, masstext, rechnen
from .angebot import ARBEITSTAGE, KALENDERWOCHE, LIEFERDATUM, WOCHEN, ist_zukaufteil
from .ausgabe import angebot as angebot_inhalt, angebotstext, eigene_zeilen_abziehen, aufrunden, haupt_zuerst, kaufm_runden, profiltext
from .optimierung import umfang
from .stammdaten import zahl_als_text

# Spalten in der vorgegebenen Reihenfolge (nicht umbenennen: das Zielprogramm liest die Titel)
KOPF_SPALTEN = (
    "Erstellungsdatum", "Datum Kunde:", "Kunden Nr.", "Kunde:", "Nachname", "Versandzone:", "Kundenanfrage:",
    "Kommentar", "Versandkosten", "Feste Versandkosten", "Versand inkl.", "Lieferzeit", "%Kunde Mat", "%Kunde Arb.",
    "%Fremdarb.", "Bearbeitungszeit", "Gesamtzeit", "Restblech min.€", "Preis", "Kundenkurzbez.", "Position",
    "Anrede", "%Aufschlag", "Rabatt(Euros)", "Aufrunden", "Angebot erstellt von")
POSITION_SPALTEN = (
    "Angebot", "Art", "ArtikelNr.", "Pos.", "Pos.Nr.", "Bestellt", "Anzahl Tafeln", "Format", "Arb.",
    "Anz. Baugruppe", "Menge", "Stückpr.", "Preis", "Preis geändert", "Werkstoff", "Werkstofftyp", "Dicke", "Fläche",
    "Gew.", "Umfang", "Maschine", "Schneiden", "Date", "L.", "B.", "Artikeltext", "Bearbeitungszeit", "Gesamtzeit",
    "zum Schneiden", "Gesamt HK(€)", "Marge Netto%", "Kommentar", "Preis/Kg", "Einsatzgewicht", "HK()",
    "Marge Netto()", "Gesamt Einkauf()", "Gesamt Einkauf(Kg)", "Verschnitt", "Liste der Arbeitsgänge")
assert len(KOPF_SPALTEN) == 26 and len(POSITION_SPALTEN) == 40
# Spalten, die das Zielprogramm als Zahl (double) liest: nur Zahl mit Punkt oder leer, nie Text oder %-Zeichen
KOPF_ZAHLEN = ("Versandkosten", "Lieferzeit", "%Kunde Mat", "%Kunde Arb.", "%Fremdarb.", "Restblech min.€", "Preis",
               "%Aufschlag", "Rabatt(Euros)", "Aufrunden")
POSITION_ZAHLEN = (
    "Art", "Pos.", "Bestellt", "Anzahl Tafeln", "Format", "Anz. Baugruppe", "Menge", "Stückpr.", "Preis",
    "Preis geändert", "Dicke", "Fläche", "Gew.", "Umfang", "L.", "B.", "zum Schneiden", "Gesamt HK(€)", "Marge Netto%",
    "Preis/Kg", "Einsatzgewicht", "HK()", "Marge Netto()", "Gesamt Einkauf()", "Gesamt Einkauf(Kg)", "Verschnitt")
KOPF_DATEI, POSITION_DATEI = "Angebotskopf.csv", "Angebotspositionen.csv"
# Schweißbaugruppen (Verbesserung P3): eigene Datei im ZIP, nur wenn das Angebot Baugruppen hat; Kopf- und
# Positionsdatei bleiben unverändert (festes Format)
BAUGRUPPE_DATEI = "Schweissbaugruppen.csv"
BAUGRUPPE_SPALTEN = ("Pos", "Artikel", "Bezeichnung", "Anzahl", "Schweisszeit_min_je_BG", "Nahtlaenge_m_je_BG",
                     "Zeit_min_je_BG", "Fertigung_EUR_je_BG", "Fremdleistung_EUR_je_BG", "Einmalkosten_EUR_je_BG",
                     "Herstellkosten_EUR_je_BG", "Preis_EUR_je_BG", "Nahtgruppen", "Arbeitsgaenge", "Richtwerte",
                     # Rüst-/Stückzeit und Zeit von Hand (12.11.2026), hinten angehängt
                     "Stueckzeit_min_je_BG", "Ruestzeit_min_je_Auftrag", "Stueckzeit_auto_min", "Ruestzeit_auto_min",
                     "Zeit_von_Hand", "Komplexitaet",
                     # Fertigungsvariante und Prozessgruppen (Patrick 01.12.2026), hinten angehängt
                     "Variante", "Mechanik_EUR_je_BG", "Oberflaeche_EUR_je_BG")
# Stückliste je Satz/Schweißbaugruppe (Roadmap Kalkulation Phase 1, ASM-003): eigene Datei, nur auf Wunsch
STUECKLISTE_SPALTEN = ("Ebene", "Satz", "Pos", "Artikel", "Bezeichnung", "Menge_je_Satz", "Menge_gesamt", "Profil",
                       "Werkstoff", "Laenge_mm", "Gewicht_kg_je_Stueck", "Zukauf")
TRENNER = ";"
DEZIMAL = "."             # Dezimaltrennzeichen der Zahlen
TIEF = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


# ------------------------------------------------------------------ Formate
def _zahl(w):
    if isinstance(w, bool) or w is None:
        return None
    if isinstance(w, (int, float)):
        return float(w)
    try:            # als Text gespeicherte Zahl ('12,5' oder '12.5')
        return float(str(w).strip().replace(",", "."))
    except ValueError:
        return None


def zahl(w, stellen=None):
    """Zahl mit DEZIMAL, ohne Tausendertrennzeichen; stellen=None: so viele Stellen wie nötig (2958, 1.5)."""
    x = _zahl(w)
    if x is None:
        return ""
    if stellen is None:
        x = kaufm_runden(x, 6)
        t = zahl_als_text(int(x) if x.is_integer() else x, None, tausender=False)
    else:
        t = zahl_als_text(kaufm_runden(x, stellen), stellen, tausender=False)
    return t.replace(",", DEZIMAL)


def geld(w):
    return zahl(w, 2)


def zeit(sekunden):
    """'HH:MM:SS' (Stunden auch über 24), auf ganze Sekunden gerundet; leer ohne gültige Zeit."""
    x = _zahl(sekunden)
    if x is None or x < 0 or x != x:
        return ""
    s = int(kaufm_runden(x, 0))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def datum(w):
    """ISO-Datum oder Zeitstempel -> 'TT.MM.JJJJ'; leer, wenn es kein Datum ist."""
    try:
        return datetime.date.fromisoformat(str(w or "")[:10]).strftime("%d.%m.%Y")
    except ValueError:
        return ""


def _text(w):
    return "" if w is None else str(w).strip()


def _einzeilig(w):
    """Mehrzeiligen Text (Angebotstext) mit ', ' in eine Zeile bringen."""
    return ", ".join(t.strip() for t in _text(w).splitlines() if t.strip())


# ------------------------------------------------------------------ Inhalt
def _werte(z, n):
    return _zahl((z or {}).get(n)) or 0.0


def _gesamtzeit_s(p, z, summen, teile_abm, profil):
    """Zeit einer Position [s]: Laserzeit × Menge + Anteil Rüsten Maschine (nach Teilen des Laufs, Muster
    eigener Lauf) und Stangenwechsel (nach Teilen des Angebots) + Rüsten je Abmessung (nach Teilen der Abmessung) + Programmierzeit der Position."""
    c = _werte(z, "stueck")
    if not c:
        return 0.0
    t = _werte(z, "laser_netto") * c
    teile = _zahl(summen.get("teile")) or 0
    if teile:
        t += _werte(summen, "stangenwechsel_s") * c / teile
        ruest = _werte(summen, "ruestzeit") * 60
        laeufe = _zahl(summen.get("laeufe")) or 1
        if laeufe > 1:          # Muster und Serie je ein Lauf: Rüsten je Lauf auf dessen Teile
            n_mu = _zahl(summen.get("teile_muster")) or 0
            lauf = n_mu if (z or {}).get("muster") == "ja" else teile - n_mu
            t += ruest / laeufe * c / lauf if lauf else 0
        else:
            t += ruest * c / teile
    n_abm = teile_abm.get(rechnen.abm_schluessel(p)) or 0
    if n_abm:
        abm = _werte(summen, "ruestzeit_abmessung")
        if (profil or {}).get("form") in rechnen.SONDERFORMEN:
            abm += _werte(summen, "ruestzeit_sonder")
        t += abm * 60 * c / n_abm
    t += _werte(z, "prog_min") * 60
    return t


def _stueckpreis(z):
    """Stückpreis wie im Angebots-PDF (ausgabe.angebot): kaufmännisch gerundet, beim Mindestpreis aufgerundet."""
    if _werte(z, "mindestpreis_teil") > 0:
        return aufrunden(_werte(z, "preis_teil"))
    return kaufm_runden(_werte(z, "preis_teil"), 2)


def _muster_text(z):
    """Kommentar eines Musterteils (Preis 0): wohin seine Kosten gehen."""
    if (z or {}).get("muster") != "ja":
        return ""
    return "Muster, Musterkosten einmalig" if _werte(z, "muster_einmal_position") > 0 else "Muster, im Serienpreis enthalten"


def _arbeitsgaenge(p, z, k):
    """'Profile [Rechteckrohr 120x60x3], Gewinde [4xM6], Zusatzarbeit [Entgraten 1 Stück]': je Arbeitsgang
    'Art [Angabe]', durch ', ' getrennt."""
    if ist_zukaufteil(p):
        out = [f"Zukaufteil [{_einzeilig(p.get('bezeichnung') or p.get('artikel'))}]"]
    else:
        out = [f"Profile [{profiltext(p.get('profil_id'), k)}]"]
        ob = rechnen.oberflaeche_von(p)
        if ob:
            out.append(f"Oberfläche [{ob}]")
        if _text(p.get("gewinde")):
            out.append(f"Gewinde [{_einzeilig(p['gewinde']).replace(', ', '; ')}]")
        if (_zahl(p.get("gravur")) or 0) > 0 or rechnen.gravur_artikel(p) > 0:
            out.append("Gravur")
    for e in (z or {}).get("zusatzarbeiten") or ():
        out.append(f"Zusatzarbeit [{e['name']} {zahl(e.get('menge'))} {e.get('einheit') or ''}]".replace(" ]", "]"))
    return ", ".join(out)


def kopf_zeile(kopf, kalk_zeilen, summen, einst, positionen, k, kunde=None, ersteller=None, pos_zeilen=None):
    """Werte des Angebotskopfs (dict Spalte -> Text). kunde: Kundendatensatz, ersteller: Name des Bearbeiters,
    pos_zeilen: positions_zeilen (Bearbeitungszeit und Gesamtzeit = Summe der Positionen)."""
    kunde = kunde or {}
    netto = angebot_inhalt(kopf, positionen, kalk_zeilen, k, einst)["netto"]
    fd = fracht_angebot.daten(kopf) or {}
    m = fracht_angebot.modus(kopf)
    lz = zahl(lieferzeit_wochen(kopf))
    pz = pos_zeilen or []
    bearb = sum(x["_bearbeitung_s"] for x in pz if x["_bearbeitung_s"] is not None)
    gesamt = sum(x["_gesamt_s"] for x in pz)
    return {
        "Erstellungsdatum": datum(kopf.get("angelegt")),
        "Datum Kunde:": datum(kopf.get("datum")),
        "Kunden Nr.": _text(kopf.get("kundennr")),
        "Kunde:": _text(kopf.get("kunde")) or _text(kunde.get("name")),
        "Nachname": _text(kunde.get("ansprechpartner")),
        "Versandzone:": _text(fd.get("zone")) or _text(kunde.get("lieferbedingung")),
        "Kundenanfrage:": _text(kopf.get("kundenreferenz")),
        "Kommentar": _text(kopf.get("bemerkung")),
        "Versandkosten": geld(summen.get("fracht")),
        "Feste Versandkosten": "True" if m == fracht_angebot.MANUELL and _werte(summen, "fracht") > 0 else "False",
        "Versand inkl.": "True" if m == fracht_angebot.ENTHALTEN else "False",
        "Lieferzeit": lz,
        "%Kunde Mat": zahl(100 * _werte(einst, "zuschlag_material")),
        "%Kunde Arb.": zahl(100 * _werte(einst, "zuschlag_fertigung")),
        "%Fremdarb.": zahl(100 * _werte(einst, "zuschlag_fremdleistung")),
        "Bearbeitungszeit": zeit(bearb) if pz else "",
        "Gesamtzeit": zeit(gesamt) if pz else "",
        # Mindestauftragswert (Einstellungen; 0, wenn er im Angebot ausgeschaltet ist)
        "Restblech min.€": geld(einst.get("mindestpreis")) if _werte(einst, "mindestpreis") > 0 else "",
        "Preis": geld(netto),
        "Kundenkurzbez.": "",
        "Position": "",
        "Anrede": "",
        "%Aufschlag": zahl(100 * _werte(einst, "gewinn")),
        "Rabatt(Euros)": "",
        "Aufrunden": "+" + zahl(0.01, 2),        # Preise werden kaufmännisch auf 1 Cent gerundet
        "Angebot erstellt von": _text(ersteller) or _text(kopf.get("bearbeiter")),
    }


def lieferzeit_wochen(kopf):
    """Lieferzeit in Wochen als Zahl (Spalte Lieferzeit): Wochen wie eingegeben, Arbeitstage / 5, Kalenderwoche und
    Lieferdatum = Wochen ab Angebotsdatum (aufgerundet auf 0,5). None ohne Zahl (nur Freitext, 'nach Absprache')."""
    kopf = kopf or {}
    art, w = kopf.get("lieferzeit_art"), _text(kopf.get("lieferzeit_wert"))
    if not w:
        return None
    try:
        if art == WOCHEN:
            return float(w)
        if art == ARBEITSTAGE:
            return float(w) / 5
        ab = datetime.date.fromisoformat(str(kopf.get("datum") or "")[:10] or datetime.date.today().isoformat())
        if art == KALENDERWOCHE:
            kw, jahr = (int(x) for x in w.split("/"))
            bis = datetime.date.fromisocalendar(jahr, kw, 1)
        elif art == LIEFERDATUM:
            bis = datetime.date.fromisoformat(w)
        else:
            return None
    except ValueError:
        return None
    return max(0.0, -(-(bis - ab).days * 2 // 7) / 2)


def positions_zeilen(kopf, positionen, ergebnis, kalk_zeilen, summen, k, tabellen, preis_zeilen=None):
    """Werte je Position (Liste von dict Spalte -> Text, dazu _bearbeitung_s und _gesamt_s für den Kopf), in der
    Reihenfolge der Positionen. Positionen ohne Kalkulation (ohne Profil) fehlen. preis_zeilen: Kalkulationszeilen
    für Stückpreis und Preis (ausgabe.eigene_zeilen_abziehen, wie im Angebots-PDF); fehlt sie, kalk_zeilen."""
    nummer = _text(kopf.get("nummer"))
    # Stangengewicht je Stangengruppe (für Einsatzgewicht und Verschnitt)
    gruppen_kg = {}
    if ergebnis and ergebnis.get("stangen"):
        for s, x in zip(ergebnis["stangen"], rechnen.stangen_werte(ergebnis, kopf, positionen, k, tabellen)):
            if x.get("gewicht") is not None:
                g = rechnen.gruppe_der_stange(s)
                gruppen_kg[g] = gruppen_kg.get(g, 0.0) + x["gewicht"]
    teile_abm = {}
    for p, z in zip(positionen, kalk_zeilen):
        if z and not ist_zukaufteil(p):
            schl = rechnen.abm_schluessel(p)       # Musterteile: eigener Lauf, eigenes Rüsten je Abmessung
            teile_abm[schl] = teile_abm.get(schl, 0) + _werte(z, "stueck")
    datum_angebot = datum(kopf.get("datum"))
    out = []
    for i, (p, z) in enumerate(zip(positionen, kalk_zeilen)):
        if not z:
            continue
        zk = ist_zukaufteil(p)
        pr = None if zk else k.profile.get(p.get("profil_id"))
        w = rechnen.position_werte(p, kopf, k, tabellen)
        c = _werte(z, "stueck")
        stueckpr = _stueckpreis(preis_zeilen[i] if preis_zeilen is not None else z)
        preis = kaufm_runden(stueckpr * c, 2)
        hk_teil, hk = _werte(z, "herstell_teil"), _werte(z, "herstell_position")
        einkauf = _werte(z, "material_position") + _werte(z, "zukauf_einstand_teil") * c
        kg_teil = w.get("gewicht")
        einsatz = None
        if not zk and c:
            g = gruppen_kg.get(rechnen.gruppe_von(p, kopf))
            if g is not None:
                einsatz = g * _werte(z, "anteil") / c
        einsatz_ges = einsatz * c if einsatz is not None else None
        verschnitt = zahl(100 * (einsatz - kg_teil) / einsatz, 0) if einsatz and kg_teil is not None else ""
        flaeche = None          # Mantelfläche außen [m²] = Umfang des Querschnitts × Teilelänge
        if pr and _zahl(p.get("laenge")):
            u = umfang(pr.get("form"), _zahl(pr.get("a")) or 0, _zahl(pr.get("b")), _zahl(pr.get("wand")),
                       _zahl(pr.get("flaeche")), p.get("profil_id"),
                       _zahl(rechnen.profil_im_angebot(pr, None, p.get("profil_id"), p.get("werkstoff_id"), k).get("r_aussen")),
                       wand_flansch=_zahl(pr.get("wand_max")))
            flaeche = u / 1000 * _zahl(p["laenge"]) / 1000 if u else None
        werkstoff = k.werkstoffe.get(p.get("werkstoff_id")) or {}
        bearb = None if zk else _zahl(z.get("laser_netto"))
        gesamt_s = 0.0 if zk else _gesamtzeit_s(p, z, summen, teile_abm, pr)
        hand = not zk and (_text(p.get("zeit_manuell")) != "" or (_zahl(p.get("preis_m")) or 0) > 0)
        je = _zahl(p.get("je_satz"))
        zeile = {
            "Angebot": nummer,
            "Art": str(len(out) + 1),
            "ArtikelNr.": _text(p.get("artikel")),
            "Pos.": zahl(p.get("pos")),
            "Pos.Nr.": "",
            "Bestellt": "0",
            "Anzahl Tafeln": "",
            "Format": "" if zk else zahl(w.get("stange")),
            "Arb.": "",
            "Anz. Baugruppe": zahl(je) if _text(p.get("satz")) and je else "1",
            "Menge": zahl(c),
            "Stückpr.": geld(stueckpr),
            "Preis": geld(preis),
            "Preis geändert": "1" if hand else "0",
            "Werkstoff": "" if zk else _text(werkstoff.get("kategorie")),
            "Werkstofftyp": "" if zk else (_text(werkstoff.get("angebotstext")) or _text(p.get("werkstoff_id"))),
            "Dicke": "" if zk or not pr else zahl(pr.get("wand")),
            "Fläche": zahl(flaeche, 3),
            "Gew.": zahl(kg_teil, 3),
            "Umfang": "" if zk else zahl(p.get("schneidweg"), 0),
            "Maschine": "" if zk else _text(kopf.get("maschine")),
            "Schneiden": "" if zk else _text(z.get("gas")).translate(TIEF),
            "Date": datum_angebot,
            "L.": "" if zk else zahl(p.get("laenge")),
            "B.": "",
            "Artikeltext": _einzeilig(angebotstext(p, k, ",", z.get("zusatzarbeiten") or (), kopf)),
            "Bearbeitungszeit": zeit(bearb),
            "Gesamtzeit": "" if zk else zeit(gesamt_s),
            "zum Schneiden": "0",
            "Gesamt HK(€)": geld(hk),
            "Marge Netto%": zahl(100 * (preis - hk) / hk, 1) if hk > 0 else "",
            "Kommentar": "; ".join(t for t in (_text(z.get("hinweis")), _muster_text(z)) if t),
            "Preis/Kg": geld(einkauf / einsatz_ges) if einsatz_ges and _werte(z, "material_position") > 0 else "",
            "Einsatzgewicht": zahl(einsatz, 3),
            "HK()": geld(hk_teil),
            "Marge Netto()": geld(preis - hk),
            "Gesamt Einkauf()": geld(einkauf),
            "Gesamt Einkauf(Kg)": zahl(einsatz_ges, 2),
            "Verschnitt": verschnitt,
            "Liste der Arbeitsgänge": _arbeitsgaenge(p, z, k),
            "_bearbeitung_s": bearb,
            "_gesamt_s": gesamt_s,
            # Rohwerte für die Satzzeile (saetze_zusammenfassen)
            "_index": i, "_stueck": c, "_gewicht": kg_teil, "_flaeche": flaeche,
            "_umfang": None if zk else _zahl(p.get("schneidweg")), "_einsatz_ges": einsatz_ges,
            "_einkauf": einkauf, "_hk": hk, "_hand": hand, "_zukauf": zk,
        }
        out.append(zeile)
    return out


def _summe(werte):
    """Summe oder None, sobald ein Wert fehlt."""
    werte = list(werte)
    return None if not werte or any(w is None for w in werte) else sum(werte)


def saetze_zusammenfassen(kopf, positionen, kalk_zeilen, pos_zeilen, k, einst):
    """Jeden Satz als eine Zeile ausgeben wie PROfirst (Supportpaket 23.11.2026, Vorlage 2613000575.CSV): ArtikelNr. =
    Satzname, Menge = Anzahl Sätze, Stückpr. = Satzpreis wie im Angebots-PDF, Gesamt = Satzpreis × Sätze; Gewicht,
    Einsatzgewicht und HK() je Satz, Zeiten, HK und Einkauf als Summe der Teile; L., B. und Artikeltext leer, Arbeitsgänge
    aller Teile ohne Doppelte. Sätze mit Schweißbaugruppe und Positionen ohne Satz bleiben einzelne Zeilen.
    Ergebnis: neue Liste (Art neu durchgezählt)."""
    from . import satz_menge
    inhalt = angebot_inhalt(kopf, positionen, kalk_zeilen, k, einst)
    satzzeilen = {str(z["satz"]): z for z in inhalt["zeilen"] if z["art"] == "satz" and not z.get("baugruppe")}
    gruppen = {}
    for z in pos_zeilen:
        name = satz_menge.name(positionen[z["_index"]])
        if name in satzzeilen:
            gruppen.setdefault(name, []).append(z)
    out, erledigt = [], set()
    for z in pos_zeilen:
        name = satz_menge.name(positionen[z["_index"]])
        if name not in gruppen:
            out.append(dict(z))
            continue
        if name in erledigt:
            continue
        erledigt.add(name)
        teile = gruppen[name]
        sz = satzzeilen[name]
        n = _zahl(sz.get("menge")) or 1
        je = {id(t): satz_menge.je_satz(positionen[t["_index"]]) for t in teile}
        erst = next((t for t in teile if not t["_zukauf"]), teile[0])
        gesamt = _zahl(sz.get("gesamt")) or 0.0
        hk = sum(t["_hk"] for t in teile)
        einkauf = sum(t["_einkauf"] for t in teile)
        einsatz_ges = _summe(t["_einsatz_ges"] for t in teile if not t["_zukauf"])
        gew = _summe((t["_gewicht"] * je[id(t)]) if t["_gewicht"] is not None else None for t in teile)
        flaeche = _summe((t["_flaeche"] * je[id(t)]) if t["_flaeche"] is not None else None
                         for t in teile if not t["_zukauf"])
        umfang_s = _summe((t["_umfang"] * je[id(t)]) if t["_umfang"] is not None else None
                          for t in teile if not t["_zukauf"])
        bearb = sum((t["_bearbeitung_s"] or 0.0) * je[id(t)] for t in teile)
        gesamt_s = sum(t["_gesamt_s"] for t in teile)
        einsatz = einsatz_ges / n if einsatz_ges is not None and n else None
        gaenge = []
        for t in teile:
            for g in t["Liste der Arbeitsgänge"].split(", "):
                if g and g not in gaenge:
                    gaenge.append(g)
        kommentare = []
        for t in teile:
            if t["Kommentar"] and t["Kommentar"] not in kommentare:
                kommentare.append(t["Kommentar"])
        neu = dict(erst)
        neu.update({
            "ArtikelNr.": name,
            "Pos.": erst["Pos."],
            "Anz. Baugruppe": "1",
            "Menge": zahl(n),
            "Stückpr.": geld(sz.get("preis")),
            "Preis": geld(gesamt),
            "Preis geändert": "1" if any(t["_hand"] for t in teile) else "0",
            "Fläche": zahl(flaeche, 3),
            "Gew.": zahl(gew, 3),
            "Umfang": zahl(umfang_s, 0),
            "L.": "", "B.": "", "Artikeltext": "",
            "Bearbeitungszeit": zeit(bearb),
            "Gesamtzeit": zeit(gesamt_s),
            "Gesamt HK(€)": geld(hk),
            "Marge Netto%": zahl(100 * (gesamt - hk) / hk, 1) if hk > 0 else "",
            "Kommentar": "; ".join(kommentare),
            "Preis/Kg": geld(einkauf / einsatz_ges) if einsatz_ges and einkauf > 0 else "",
            "Einsatzgewicht": zahl(einsatz, 3),
            "HK()": geld(hk / n) if n else "",
            "Marge Netto()": geld(gesamt - hk),
            "Gesamt Einkauf()": geld(einkauf),
            "Gesamt Einkauf(Kg)": zahl(einsatz_ges, 2),
            "Verschnitt": zahl(100 * (einsatz - gew) / einsatz, 0) if einsatz and gew is not None else "",
            "Liste der Arbeitsgänge": ", ".join(gaenge),
            "_bearbeitung_s": bearb, "_gesamt_s": gesamt_s,
        })
        out.append(neu)
    for nr, z in enumerate(out, 1):
        z["Art"] = str(nr)
    return out


def daten(kopf, positionen, ergebnis, kalk_zeilen, summen, k, tabellen, einst, kunde=None, ersteller=None,
          als_satz=False):
    """(Kopfzeile, Positionszeilen) als Listen von Texten in der Spaltenreihenfolge. als_satz: jeder Satz eine Zeile
    (saetze_zusammenfassen, PROfirst-Vorlage)."""
    # C-2026-008 (C8-01/C8-02): Stückpreise wie im Angebots-PDF; Rüsten/Programmierung und Mindermengenzuschlag, die
    # das PDF als eigene Zeile zeigt, auch hier als eigene Zeile – sonst fehlten sie bei Satz als Zeile ganz.
    preis_zeilen, _, _ = eigene_zeilen_abziehen(kopf, positionen, kalk_zeilen, einst)
    pz = positions_zeilen(kopf, positionen, ergebnis, kalk_zeilen, summen, k, tabellen, preis_zeilen)
    if als_satz:
        pz = saetze_zusammenfassen(kopf, positionen, kalk_zeilen, pz, k, einst)
    pz = pz + einmal_zeilen(kopf, positionen, kalk_zeilen, k, einst, len(pz))
    kz = kopf_zeile(kopf, kalk_zeilen, summen, einst, positionen, k, kunde, ersteller, pz)
    return [kz[s] for s in KOPF_SPALTEN], [[z[s] for s in POSITION_SPALTEN] for z in pz]


EINMAL_ARTIKEL = {"ruesten": "Rüsten/Programmierung", "mindermenge": "Mindermengenzuschlag"}


def einmal_zeilen(kopf, positionen, kalk_zeilen, k, einst, vorher=0):
    """Zeilen für Beträge, die das Angebots-PDF als eigene Zeile zeigt und die vorher in den Stückpreisen steckten:
    Rüsten und Programmierung (einmal_zeile) und Mindermengenzuschlag (mindermenge_zeile). Betrag und Text genau wie
    im PDF; Menge 1, ArtikelNr. siehe EINMAL_ARTIKEL. vorher: Anzahl Zeilen davor (Spalte Art)."""
    out = []
    for z in angebot_inhalt(kopf, positionen, kalk_zeilen, k, einst)["zeilen"]:
        art = "ruesten" if z.get("ruesten") else "mindermenge" if z.get("mindermenge") else None
        if z["art"] != "einmal" or art is None:
            continue
        zeile = {s: "" for s in POSITION_SPALTEN}
        zeile.update({
            "Angebot": _text(kopf.get("nummer")), "Art": str(vorher + len(out) + 1),
            "ArtikelNr.": EINMAL_ARTIKEL[art], "Bestellt": "0", "Anz. Baugruppe": "1", "Menge": "1",
            "Stückpr.": geld(z["preis"]), "Preis": geld(z["gesamt"]), "Preis geändert": "0",
            "Date": datum(kopf.get("datum")), "Artikeltext": _einzeilig(z["text"]), "zum Schneiden": "0",
            "Kommentar": "einmalig je Auftrag",
            "_bearbeitung_s": None, "_gesamt_s": 0.0,
        })
        out.append(zeile)
    return out


def baugruppen_zeilen(positionen, kalk_zeilen):
    """Eine Zeile je Schweißbaugruppe (Texte in BAUGRUPPE_SPALTEN): Zeiten, Nahtlänge und Kosten je Baugruppe aus der
    Kalkulation. Leer ohne Baugruppe."""
    out = []
    for p, z in zip(positionen, kalk_zeilen):
        if not z or not z.get("baugruppe"):
            continue
        bz = z.get("bg_zeilen") or ()
        zt = z.get("bg_zeiten") or {}
        out.append([zahl(p.get("pos"), 0), _text(p.get("artikel")), _einzeilig(p.get("bezeichnung")),
                    zahl(p.get("stueck"), 0), zahl(z.get("bg_schweiss_min"), 2),
                    zahl(sum((z.get("bg_naht_m") or {}).values()), 3), zahl(z.get("bg_zeit_min"), 2),
                    geld(z.get("bg_eigen_teil")), geld(z.get("bg_fremd_teil")), geld(z.get("bg_einmal_teil")),
                    geld(z.get("herstell_teil")), geld(z.get("preis_teil")),
                    str(sum(1 for x in bz if x["art"] == "Naht")), str(sum(1 for x in bz if x["art"] != "Naht")),
                    "ja" if any((x.get("werte") or {}).get("richtwert") for x in bz) else "nein",
                    zahl(zt.get("stueck_min"), 2), zahl(zt.get("ruest_min"), 2), zahl(zt.get("auto_komplex_min"), 2),
                    zahl(zt.get("auto_ruest_min"), 2), "ja" if zt.get("hand") else "nein",
                    zahl(zt.get("komplex", 1), 2)] + _bg_gruppen_spalten(p, z, bz))
    return out


def _bg_gruppen_spalten(p, z, bz):
    """Variante (leer = alle Arbeitsgänge) und Kosten der Prozessgruppen Mechanik und Oberfläche je Baugruppe
    (laufend + Einmalbeträge umgelegt; Oberfläche mit Vorbehandlung)."""
    from . import baugruppe, bg_prozess
    bg = baugruppe.lesen(p.get("baugruppe")) or {}
    gr = {a.get("id"): bg_prozess.gruppe(a) for a in bg.get("arbeitsgaenge") or ()}
    c = z.get("stueck") or p.get("stueck") or 0
    summe = {bg_prozess.MECHANIK: 0.0, bg_prozess.OBERFLAECHE: 0.0}
    for x in bz:
        g = gr.get(x.get("id")) if x["art"] != "Naht" else None
        g = bg_prozess.OBERFLAECHE if g == bg_prozess.OB_VOR else g
        if g in summe:
            summe[g] += x["kosten"] + (x.get("einmal") or 0.0) / c if c else x["kosten"]
    v = bg_prozess.gewaehlt(bg)
    return [_text(v["name"]) if v else "", geld(summe[bg_prozess.MECHANIK]), geld(summe[bg_prozess.OBERFLAECHE])]


def stueckliste_zeilen(kopf, positionen, k, tabellen):
    """Stückliste (Texte in STUECKLISTE_SPALTEN, ASM-003): je Satz bzw. Schweißbaugruppe eine Kopfzeile (Ebene 1:
    Anzahl Sätze, bei der Baugruppe ihr Artikel und Gewicht) und darunter ihre Teile (Ebene 2: Stück je Satz und
    gesamt); Einzelteile ohne Satz als Ebene 1 danach. Gewicht je Stück wie in der Kalkulation (ohne Profil leer)."""
    from .angebot import aktiv, ist_baugruppe
    aktive = [p for p in positionen if aktiv(p)]

    def satz(p):
        return _text(p.get("satz"))

    def gewicht(p):
        try:
            return rechnen.position_werte(p, kopf, k, tabellen).get("gewicht")
        except Exception:       # unvollständige Position: Gewicht leer, Export nie abbrechen
            return None

    def zeile(ebene, s, p, je, gesamt):
        zk = ist_zukaufteil(p)
        bez = _einzeilig(p.get("bezeichnung"))
        if p.get("bg_haupt") == "ja" and ebene == 2:       # ASM-002: Hauptbauteil kenntlich
            bez = f"{bez} (Hauptbauteil)" if bez else "Hauptbauteil"
        return [str(ebene), s, zahl(p.get("pos")), _text(p.get("artikel")), bez,
                zahl(je), zahl(gesamt), "" if zk or ist_baugruppe(p) else _text(p.get("profil_id")),
                "" if zk or ist_baugruppe(p) else _text(p.get("werkstoff_id")),
                "" if zk or ist_baugruppe(p) else zahl(p.get("laenge")), zahl(gewicht(p), 3),
                "ja" if zk else "nein"]

    out, saetze = [], []
    for p in aktive:
        if satz(p) and satz(p) not in saetze:
            saetze.append(satz(p))
    for s in saetze:
        teile = [p for p in aktive if satz(p) == s]
        n = max(1, int(max((rechnen.saetze_von(p) or 0 for p in teile), default=0) + 0.5))
        bg = next((p for p in teile if ist_baugruppe(p)), None)
        if bg is not None:
            out.append(zeile(1, s, bg, 1, n))
        else:
            out.append(["1", s, "", "", f"Satz {s}", "1", zahl(n), "", "", "", "", "nein"])
        for p in (haupt_zuerst(teile) if bg is not None else teile):
            if p is not bg:
                je = _zahl(p.get("je_satz"))
                out.append(zeile(2, s, p, je if je and je >= 1 else 1, p.get("stueck")))
    for p in aktive:
        if not satz(p):
            out.append(zeile(1, "", p, "", p.get("stueck")))
    return out


# ------------------------------------------------------------------ Dateien
def csv_bytes(spalten, zeilen):
    """CSV als Bytes: UTF-8 mit BOM, Semikolon, CRLF, Anführungszeichen nur wo nötig."""
    puffer = io.StringIO(newline="")
    w = csv.writer(puffer, delimiter=TRENNER, quotechar='"', quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    w.writerow(spalten)
    for z in zeilen:
        if len(z) != len(spalten):
            raise ValueError(f"Zeile mit {len(z)} statt {len(spalten)} Spalten")
        w.writerow([masstext.text(x) if isinstance(x, str) else x for x in z])   # Abmessungen kompakt
    return puffer.getvalue().encode("utf-8-sig")


def _sicher_schreiben(pfad, inhalt):
    """Erst in eine Hilfsdatei daneben, dann ersetzen: ein Fehler lässt keine halbe Datei zurück."""
    pfad = Path(pfad)
    fd, tmp = tempfile.mkstemp(prefix=".export_", dir=str(pfad.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(inhalt)
        os.replace(tmp, pfad)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def kopf_csv(pfad, kopfzeile):
    _sicher_schreiben(pfad, csv_bytes(KOPF_SPALTEN, [kopfzeile]))


def positionen_csv(pfad, pos_zeilen):
    _sicher_schreiben(pfad, csv_bytes(POSITION_SPALTEN, pos_zeilen))


def baugruppen_csv(pfad, bg_zeilen):
    _sicher_schreiben(pfad, csv_bytes(BAUGRUPPE_SPALTEN, bg_zeilen))


def stueckliste_csv(pfad, zeilen):
    _sicher_schreiben(pfad, csv_bytes(STUECKLISTE_SPALTEN, zeilen))


def zip_schreiben(pfad, kopfzeile, pos_zeilen, bg_zeilen=None):
    """ZIP mit Angebotskopf.csv und Angebotspositionen.csv, mit Baugruppen dazu Schweissbaugruppen.csv."""
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(KOPF_DATEI, csv_bytes(KOPF_SPALTEN, [kopfzeile]))
        z.writestr(POSITION_DATEI, csv_bytes(POSITION_SPALTEN, pos_zeilen))
        if bg_zeilen:
            z.writestr(BAUGRUPPE_DATEI, csv_bytes(BAUGRUPPE_SPALTEN, bg_zeilen))
    _sicher_schreiben(pfad, puffer.getvalue())


# ------------------------------------------------------------------ ProFirst-Vorlage (Patrick 20.11.2026)
# Nachbau der Dateien, die PROfirst selbst schreibt (Vorlage 2613000479.CSV und 2613000479_HEADER.CSV aus dem
# Supportpaket 20.11.2026): Dateinamen „<Angebotsnummer>.CSV“ (Positionen) und „<Angebotsnummer>_HEADER.CSV“ (Kopf),
# Windows-1252 ohne BOM, Semikolon auch am Zeilenende, CRLF; Erstellungsdatum und „Date“ mit Uhrzeit, „Pos.“ immer
# 1, „Format“ leer, „Rabatt(Euros)“ 0, Beträge ohne unnötige Nachkommastellen im Kopf (Versandkosten 360), Preis im
# Kopf = Summe der Positionen, Kundenkurzbez. = Kundenname in Großbuchstaben. Bewusst wie bisher (PROfirst meldete
# beim Einlesen „double“-Fehler, 28.10.2026): Lieferzeit in Wochen als Zahl, Marge Netto% und Verschnitt ohne %.
CSV_FORMAT = "csv_format"           # Einstellung: "profirst" (Vorgabe) oder "bisher" (Angebotskopf.csv/-positionen.csv)
PROFIRST, BISHER = "profirst", "bisher"
PROFIRST_KODIERUNG = "cp1252"
CSV_SATZ_ZEILE = "csv_satz_zeile"     # Einstellung: "nein" = Satzteile einzeln wie bisher (Vorgabe ja)


def format_von(db_einstellung):
    """Gewähltes CSV-Format aus dem Wert der Einstellung csv_format."""
    return BISHER if str(db_einstellung or "").strip().lower() == BISHER else PROFIRST


def profirst_dateinamen(kopf):
    """(Positionen, Kopf): ('2613000479.CSV', '2613000479_HEADER.CSV')."""
    nr = re.sub(r'[\\/:*?"<>|\x00-\x1f\s]', "_", _text((kopf or {}).get("nummer"))) or "ohne_Nummer"
    return f"{nr}.CSV", f"{nr}_HEADER.CSV"


def _zeitstempel(w):
    """'TT.MM.JJJJ HH:MM:SS' aus ISO-Zeitstempel; nur Datum -> 00:00:00; leer ohne Datum."""
    s = str(w or "").strip().replace("T", " ")
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(s[:19] if f.endswith("%S") else s[:16] if f.endswith("%M") else s[:10],
                                              f).strftime("%d.%m.%Y %H:%M:%S")
        except ValueError:
            pass
    return ""


# PPEASE liest die Texte der Positionsdatei nicht als Windows-1252: aus „Oberfläche“ wurde „Oberfl che“, aus „Ø“ ein
# „?“ (Supportpaket 23.11.2026). PROfirst schreibt dort nur ASCII („Profile [Rundrohr 54x2]“), also ebenso.
PPEASE_TEXTSPALTEN = ("Werkstofftyp", "Artikeltext", "Kommentar", "Liste der Arbeitsgänge")
_PPEASE_ERSATZ = (("Ø ", ""), ("Ø", ""), ("ø", ""), ("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("Ä", "Ae"), ("Ö", "Oe"),
                  ("Ü", "Ue"), ("ß", "ss"), ("°", " Grad"), ("×", "x"), ("€", "EUR"), ("²", "2"), ("³", "3"),
                  ("µ", "u"), ("±", "+/-"), ("–", "-"), ("—", "-"), ("„", "'"), ("“", "'"), ("”", "'"), ("‚", "'"),
                  ("‘", "'"), ("’", "'"), ("\u00a0", " "))


def ppease_text(w):
    """Text nur aus ASCII-Zeichen, wie PROfirst ihn für PPEASE schreibt: Ø entfällt ('Rundrohr Ø 54x2' ->
    'Rundrohr 54x2'), Umlaute als ae/oe/ue, ß als ss, ° als ' Grad'; übrige Akzente ohne Zeichen (é -> e)."""
    import unicodedata
    t = _text(w)
    for alt, neu in _PPEASE_ERSATZ:
        t = t.replace(alt, neu)
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"  +", " ", t).strip()


def ppease_feld(w):
    """Ein Feld der PROfirst/PPEASE-Datei ohne Semikolon, Anführungszeichen und Zeilenumbruch. PPEASE liest die CSV
    ohne Anführungszeichen-Regel: ein Semikolon im Text („Gewinde [6xM5; 4xM10]“) trennt dort eine neue Spalte, alle
    folgenden Spalten rutschen, und im Zusatztext stand „181.4301 EN10217-7“ statt „Quadratrohr 100x100x5“
    (Supportpaket 25.11.2026, Angebot 2026-00167). In eckigen Klammern wird aus „;“ ein „ /“, sonst ein Komma."""
    if not isinstance(w, str):
        return w
    t = ", ".join(x.strip() for x in w.splitlines() if x.strip()) if ("\n" in w or "\r" in w) else w
    t = re.sub(r"\[[^\]]*\]", lambda m: re.sub(r"\s*;\s*", " / ", m.group(0)), t)   # Gewinde [6xM5 / 4xM10]
    t = re.sub(r"\s*;\s*", ", ", t).replace('"', "'")
    return re.sub(r"(, )+", ", ", t).strip().strip(",").strip()


def profirst(kopf, kopfzeile, pos_zeilen, kunde=None):
    """Kopf- und Positionszeilen (Listen in KOPF_SPALTEN/POSITION_SPALTEN) auf die PROfirst-Vorlage umstellen;
    gibt neue Listen zurück."""
    kunde = kunde or {}
    ki = {s: i for i, s in enumerate(KOPF_SPALTEN)}
    pi = {s: i for i, s in enumerate(POSITION_SPALTEN)}
    k = list(kopfzeile)
    erstellt = _zeitstempel(kopf.get("angelegt")) or (k[ki["Erstellungsdatum"]] + " 00:00:00" if
                                                      k[ki["Erstellungsdatum"]] else "")
    k[ki["Erstellungsdatum"]] = erstellt
    for s in ("Versandkosten", "Restblech min.€"):
        k[ki[s]] = zahl(k[ki[s]]) if k[ki[s]] else k[ki[s]]
    if not k[ki["Restblech min.€"]]:
        k[ki["Restblech min.€"]] = "0"
    k[ki["Rabatt(Euros)"]] = k[ki["Rabatt(Euros)"]] or "0"
    name = k[ki["Kunde:"]]
    k[ki["Kundenkurzbez."]] = _text(kunde.get("kurzname")).upper() or name.upper()
    summe = sum(_zahl(z[pi["Preis"]]) or 0.0 for z in pos_zeilen)
    k[ki["Preis"]] = geld(summe)
    k = [ppease_feld(w) for w in k]
    out = []
    for z in pos_zeilen:
        z = list(z)
        z[pi["Pos."]] = "1"
        z[pi["Format"]] = ""
        z[pi["Date"]] = erstellt or z[pi["Date"]]
        for s in PPEASE_TEXTSPALTEN:
            z[pi[s]] = ppease_text(z[pi[s]])
        out.append([ppease_feld(w) for w in z])
    return k, out


def profirst_bytes(spalten, zeilen):
    """CSV wie PROfirst: Windows-1252 ohne BOM, Semikolon, jede Zeile endet mit ';', CRLF; nicht darstellbare Zeichen
    als '?'."""
    puffer = io.StringIO(newline="")
    w = csv.writer(puffer, delimiter=TRENNER, quotechar='"', quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    w.writerow(list(spalten) + [""])            # leere letzte Zelle = Semikolon am Zeilenende
    for z in zeilen:
        if len(z) != len(spalten):
            raise ValueError(f"Zeile mit {len(z)} statt {len(spalten)} Spalten")
        w.writerow(list(z) + [""])
    return puffer.getvalue().encode(PROFIRST_KODIERUNG, errors="replace")


