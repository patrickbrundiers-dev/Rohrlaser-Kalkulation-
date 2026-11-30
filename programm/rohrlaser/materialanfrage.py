"""Materialanfrage per E-Mail: Stangenbedarf aus der Optimierung (nur Eigenmaterial) je Profil + Werkstoff +
Oberfläche + Lieferlänge, Lieferant aus 'Lieferlängen' bzw. 'Preise', E-Mail-Adresse aus den Lieferanten.

Versand: Das Programm sendet nie selbst. 'In Outlook öffnen' legt über PowerShell (COM, klassisches Outlook) eine
E-Mail mit Empfänger, Betreff und Text an und zeigt sie an; gesendet wird nur mit dem Klick in Outlook.
Ohne klassisches Outlook (z. B. neues Outlook, keine COM-Schnittstelle) entsteht eine E-Mail-Datei (.eml, als
Entwurf markiert) in der Ablage, die das Standard-Mailprogramm öffnet.

Betreff und Text kommen aus Vorlagen in den Einstellungen (Platzhalter {angebot}, {kunde}, {positionen}, {datum},
{absender}). Je Zeile optional der Zuschnitt beim Lieferanten (12-m-Stange geschnitten auf die Stangenlängen der
Planung) und die Anforderungen des Werkstoffs (Prüfbescheinigung, Herkunft EU, Maßtoleranzen nach Norm). Die
Signatur setzt Outlook selbst (Standardsignatur für neue E-Mails); die E-Mail-Datei bekommt die eigene Signatur aus
den Einstellungen.
"""
import html
import re
import json
import subprocess
import sys
import tempfile
from email.message import EmailMessage
from email.utils import formatdate
from datetime import date
from pathlib import Path
import mimetypes

from . import naht, rechnen
from .stammdaten import EINSTELLUNG, GESCHABT, OHNE_NAHT
from .ausgabe import kaufm_runden, profiltext
from .angebot import ist_zukaufteil

OHNE_LIEFERANT = "(ohne Lieferant)"


def _lieferant(profil, werkstoff, laenge, tabellen):
    for z in tabellen.get("lieferlaengen") or ():
        if z.get("profil_id") == profil and z.get("werkstoff_id") == werkstoff and z.get("laenge") == laenge \
                and z.get("lieferant"):
            return z["lieferant"]
    for z in tabellen.get("preise") or ():
        if z.get("profil_id") == profil and z.get("werkstoff_id") == werkstoff and z.get("lieferant"):
            return z["lieferant"]
    return None


def bedarf(positionen, ergebnis, k, tabellen, werte=None, kopf=None):
    """Zeilen der Anfrage aus der Optimierung: [{profil, werkstoff, oberflaeche, laenge, stangen, gewicht, lieferant,
    pos (Positionsnummern), text, zuschnitte (je zugeschnittener Stange die Stangenlängen), anforderungen (Text),
    naht_noetig (Gruppe hat Rechteckrohr-Teile mit fester Naht), naht (Seite der Schweißnaht der Lieferstange oder
    None, naht.stange_lage)}]. Kundenmaterial fehlt (der Kunde liefert es). werte = stangen_werte (Gewicht je
    Stange), sonst ohne Gewicht. kopf = Angebot (eingetragene Nahtlage der Lieferstangen)."""
    zeilen = {}
    gewichte = {s["nr"]: w.get("gewicht") for s, w in zip((ergebnis or {}).get("stangen") or (), werte or ())}
    for s in (ergebnis or {}).get("stangen") or ():
        if s.get("beistellung"):
            continue
        schl = (s["profil"], s["werkstoff"], s.get("oberflaeche") or "", s["stange"])
        z = zeilen.setdefault(schl, dict(art="rohr", profil=s["profil"], werkstoff=s["werkstoff"],
                                         oberflaeche=s.get("oberflaeche") or "", laenge=s["stange"], stangen=0,
                                         gewicht=0.0, pos=[], artikel=[], idx=[],
                                         lieferant=_lieferant(s["profil"], s["werkstoff"], s["stange"], tabellen)))
        z["stangen"] += 1
        if s.get("werkstuecke"):        # vom Lieferanten zugeschnitten (z. B. 12 m in Stangen bis zur Beladelänge)
            z.setdefault("zuschnitte", []).append(tuple(w["laenge"] for w in s["werkstuecke"]))
        g = gewichte.get(s["nr"])
        z["gewicht"] = z["gewicht"] + g if isinstance(g, (int, float)) and z["gewicht"] is not None else None
        for t in s.get("teile") or ():
            i = t.get("index", -1)
            if 0 <= i < len(positionen) and not ist_zukaufteil(positionen[i]):
                p = positionen[i]
                nr = str(p.get("pos") or p.get("artikel") or i + 1)
                if nr not in z["pos"]:
                    z["pos"].append(nr)
                if i not in z["idx"]:
                    z["idx"].append(i)          # Positionen der Zeile (andere Stangenlänge neu planen, 18.11.2026)
                if (p.get("artikel") or "").strip() and p["artikel"].strip() not in z["artikel"]:
                    z["artikel"].append(p["artikel"].strip())     # Artikelnummern in der Anfrage (13.11.2026)
    out = list(zeilen.values())
    for z in out:
        z.setdefault("zuschnitte", [])
        ra = rechnen.rohrart(z["werkstoff"], k, kopf, z["profil"])      # Angebot vor Werkstoff (31.10.2026)
        z["anforderungen"] = anforderungen(z["werkstoff"], k, ra)
        nahtlos = ra in OHNE_NAHT    # ohne Naht: keine Lage
        z["naht_noetig"] = not nahtlos and bool(naht.stange_gefordert(positionen, z["profil"], z["werkstoff"], k.profile))
        z["naht"] = None if nahtlos else naht.stange_lage(kopf, positionen, z["profil"], z["werkstoff"], k.profile)[0]
        z["text"] = zeile_text(z, k)
    return out


# Menge in der Anfrage angeben als (Patrick 18.11.2026: Stangenlänge und Gewicht als Auswahl)
STANGEN_GEWICHT, NUR_STANGEN, NUR_GEWICHT = "Stangen und Gewicht", "Stangen", "Gewicht (kg)"
MENGE_ALS = (NUR_STANGEN, STANGEN_GEWICHT, NUR_GEWICHT)
MENGE_ALS_EINSTELLUNG = "anfrage_menge_als"


def _stangen_text(n):
    return f"{rechnen.zahl(n, 0)} {'Stange' if n == 1 else 'Stangen'}"


def _kg(z, n):
    """Gewicht für n Stangen der Zeile (anteilig) oder None."""
    g = z.get("gewicht")
    return g * n / z["stangen"] if g and z.get("stangen") else None


LAENGE_OHNE_ANGABE = 6000           # Patrick 18.11.2026: Stangenlänge 6.000 mm nicht in der E-Mail nennen


def laenge_text(laenge, vorne=", à "):
    """', à 12.000 mm' bzw. '' bei 6.000 mm (Standardlänge, nicht nennen)."""
    if laenge is None or abs(laenge - LAENGE_OHNE_ANGABE) < 0.5:
        return ""
    return f"{vorne}{_mm(laenge)} mm"


def zeile_text(z, k, stangen=None, als=None):
    """'3 Stangen Quadratrohr 40x40x3, S235 EN10219' (+ ', à 12.000 mm' außer bei 6.000 mm); als = MENGE_ALS
    (Vorgabe nur Stangen, Patrick 18.11.2026: Gewicht in der E-Mail nicht nötig): STANGEN_GEWICHT mit '(ca. 63 kg)',
    NUR_GEWICHT 'ca. 63 kg Quadratrohr …, Stangen à 12.000 mm (3 Stangen)' (ohne bekanntes Gewicht wie Stangen)."""
    n = z["stangen"] if stangen is None else stangen
    w = (k.werkstoffe.get(z["werkstoff"]) or {}).get("angebotstext") or z["werkstoff"]
    kg = _kg(z, n)
    material = f"{profiltext(z['profil'], k)}, {w}" + (f", {z['oberflaeche']}" if z["oberflaeche"] else "")
    if als == NUR_GEWICHT and kg:
        return (f"ca. {rechnen.zahl(kg, 0)} kg {material}" + laenge_text(z["laenge"], ", Stangen à ")
                + f" ({_stangen_text(n)})")
    gew = f" (ca. {rechnen.zahl(kg, 0)} kg)" if kg and als == STANGEN_GEWICHT else ""
    return f"{_stangen_text(n)} {material}{laenge_text(z['laenge'])}{gew}"


# ---------------------------------------------------------------------- Staffelmengen (Patrick 18.11.2026)
def stangen_summen(stangen, werte=None):
    """Eigenmaterial eines Schnittplans: {(Profil, Werkstoff, Oberfläche): {Lieferlänge: dict(stangen, gewicht,
    zuschnitte)}}; Kundenmaterial fehlt. werte = rechnen.stangen_werte (Gewicht je Stange)."""
    gewichte = {s["nr"]: w.get("gewicht") for s, w in zip(stangen or (), werte or ())}
    out = {}
    for s in stangen or ():
        if s.get("beistellung"):
            continue
        x = out.setdefault((s["profil"], s["werkstoff"], s.get("oberflaeche") or ""), {}).setdefault(
            s["stange"], dict(stangen=0, gewicht=0.0, zuschnitte=[]))
        x["stangen"] += 1
        g = gewichte.get(s["nr"])
        x["gewicht"] = x["gewicht"] + g if isinstance(g, (int, float)) and x["gewicht"] is not None else None
        if s.get("werkstuecke"):
            x["zuschnitte"].append(tuple(w["laenge"] for w in s["werkstuecke"]))
    return out


def stufe_name(zeilen):
    """Name einer Staffel-Stufe für die Anfrage: Bezeichnung der Stufe, sonst die Menge ('50 Stück', '10 Sätze'),
    bei verschiedenen Mengen 'Stufe 2'."""
    x = zeilen[0]
    if (x.get("stufe_name") or "").strip():
        return x["stufe_name"].strip()
    mengen = {(x.get("menge"), x.get("einheit") or "Stück") for x in zeilen}
    if len(mengen) == 1:
        m, e = mengen.pop()
        e = "Sätze" if e == "Satz" and m != 1 else e
        return f"{rechnen.zahl(m, 0)} {e}"
    return f"Stufe {x.get('stufe_nr') or ''}".strip()


def stufen(staffel_zeilen):
    """Staffel-Stufen mit Schnittplan aus den gerechneten Staffelpreisen (staffeln.rechnen_alle): [(Name,
    Mengenzeilen der Stufe, Schnittschema)]; Stufen ohne gültigen Lauf (veraltet, Fehler) fehlen."""
    from .staffeln import schema_der_zeile
    gruppen = {}
    for x in staffel_zeilen or ():
        schl = ("stufe", x["stufe"]) if x.get("stufe") is not None else ("zeile", x.get("stufe_id"), x.get("menge"))
        gruppen.setdefault(schl, []).append(x)
    out = []
    for rows in gruppen.values():
        sch = next((schema_der_zeile(staffel_zeilen, x) for x in rows if schema_der_zeile(staffel_zeilen, x)), None)
        if sch and sch.get("stangen"):
            out.append((stufe_name(rows), rows, sch))
    return out


def staffeln_eintragen(zeilen, staffel_zeilen):
    """Je Rohrzeile der Anfrage z['staffeln'] = [dict(name, teile=[dict(laenge, stangen, gewicht)])]: die Stangen,
    die jede Staffel-Stufe von diesem Material braucht (Schnittplan der Stufe). Andere Lieferlängen der Stufe
    gehören zur Zeile mit dieser Länge, sonst zur ersten Zeile des Materials. Ergebnis: Anzahl der Stufen."""
    rohr = [z for z in zeilen if z.get("art", "rohr") == "rohr"]
    for z in rohr:
        z["staffeln"] = []
    alle = stufen(staffel_zeilen)
    for name, _, sch in alle:
        summen = stangen_summen(sch["stangen"], sch.get("werte"))
        for schl, laengen in summen.items():
            ziele = [z for z in rohr if (z["profil"], z["werkstoff"], z["oberflaeche"] or "") == schl]
            if not ziele:
                continue
            je = {}
            for laenge, x in sorted(laengen.items()):
                z = next((z for z in ziele if z["laenge"] == laenge), ziele[0])
                je.setdefault(id(z), (z, []))[1].append(dict(laenge=laenge, stangen=x["stangen"], gewicht=x["gewicht"]))
            for z, teile in je.values():
                z["staffeln"].append(dict(name=name, teile=teile))
    return len(alle)


def staffel_text(z, als=None):
    """'Bitte auch anbieten: 11 Stangen (ca. 460 kg); 22 Stangen (ca. 920 kg)' bzw. '' ohne Stufen. Nur die
    Materialmengen je Staffel-Stufe; die Stückzahlen der Staffel (50 Stück …) stehen nie in der E-Mail (Patrick
    18.11.2026)."""
    teile = []
    for st in z.get("staffeln") or ():
        stuecke = []
        for t in st["teile"]:
            n, kg = t["stangen"], t.get("gewicht")
            laenge = laenge_text(t["laenge"], " à ") if t["laenge"] != z["laenge"] else ""
            if als == NUR_GEWICHT and kg:
                stuecke.append(f"ca. {rechnen.zahl(kg, 0)} kg ({_stangen_text(n)}{laenge})")
            else:
                stuecke.append(_stangen_text(n) + laenge + (f" (ca. {rechnen.zahl(kg, 0)} kg)" if kg and als == STANGEN_GEWICHT
                                                            else ""))
        teile.append(" + ".join(stuecke))
    teile = list(dict.fromkeys(teile))         # gleiche Menge in zwei Stufen nur einmal
    return ("Bitte auch anbieten: " + "; ".join(teile)) if teile else ""


def staffel_stufen_text(z):
    """Nur im Programm (Tooltip): 'Staffeln: 50 Stück 11 Stangen, 100 Stück 22 Stangen' bzw. ''."""
    teile = [f"{st['name']} {' + '.join(_stangen_text(t['stangen']) for t in st['teile'])}"
             for st in z.get("staffeln") or ()]
    return ("Staffeln: " + ", ".join(teile)) if teile else ""


def neu_planen(z, laenge, positionen, kopf, k, tabellen, einst=None, staffel_zeilen=()):
    """Zeile der Anfrage mit einer anderen Stangenlänge (Patrick 18.11.2026): die Positionen der Zeile werden mit
    dieser Lieferlänge neu optimiert wie beim Übernehmen im Vergleich der Lieferlängen (eigener Lauf mit
    laengenwahl, auch mit Zuschnitt beim Lieferanten, wenn die Stange länger ist als die Maschine; das Angebot bleibt
    unverändert), ebenso jede Staffel-Stufe mit ihren Stückzahlen. Ergebnis dict(laenge, stangen, gewicht,
    zuschnitte, staffeln); ValueError, wenn die Länge nicht lieferbar oder nicht ausführbar ist."""
    from .staffeln import szenario, txt
    schl = (z["profil"], z["werkstoff"], z["oberflaeche"] or "")
    idx = [i for i in z.get("idx") or () if 0 <= i < len(positionen)]
    if not idx:
        raise ValueError("Zur Zeile gehören keine Positionen.")
    einst_ = dict(einst or {}, laenge_vergleich="ja")       # Varianten der Lieferlängen immer planen

    def fehler_pruefen(erg):
        if erg.get("fehler"):
            f = erg["fehler"][0]
            raise ValueError(f"Pos. {f.get('pos') or ''}: {f.get('grund') or 'nicht eingeplant'}".strip())

    def lauf(stueck):
        pos = [dict(positionen[i], stueck=stueck[i]) for i in idx if stueck.get(i)]
        if not pos:
            return None
        erg = rechnen.optimieren(dict(kopf, laengenwahl=None), pos, k, tabellen, einst_)
        fehler_pruefen(erg)
        vg = next((v for v in erg.get("laengen") or () if (v["profil"], v["werkstoff"], v["oberflaeche"] or "") == schl
                   and not v.get("ausgenommen")), None)
        if vg is not None and laenge != vg["stange"]:
            erg = rechnen.optimieren(dict(kopf, laengenwahl={vg["schluessel"]: laenge}), pos, k, tabellen, einst_)
            fehler_pruefen(erg)
        summen = stangen_summen(erg["stangen"], rechnen.stangen_werte(erg, kopf, pos, k, tabellen)).get(schl) or {}
        if summen and laenge not in summen:
            raise ValueError("Mit dieser Lieferlänge nicht ausführbar (Lieferlängen, Maschine).")
        return summen
    haupt = lauf({i: positionen[i].get("stueck") for i in idx})
    if not haupt:
        raise ValueError("Keine Stangen geplant.")
    x = dict(stangen=0, gewicht=0.0, zuschnitte=[])
    for v in haupt.values():
        x["stangen"] += v["stangen"]
        x["gewicht"] = x["gewicht"] + v["gewicht"] if x["gewicht"] is not None and v["gewicht"] is not None else None
        x["zuschnitte"] += v["zuschnitte"]
    staffeln = []
    for name, rows, _ in stufen(staffel_zeilen):
        stueck = {}
        for r in rows:
            stueck.update(szenario(txt(r.get("schluessel")), r.get("menge"), positionen)[1])
        st = lauf(stueck)
        if st:
            staffeln.append(dict(name=name, teile=[dict(laenge=ln, stangen=v["stangen"], gewicht=v["gewicht"])
                                                   for ln, v in sorted(st.items())]))
    return dict(laenge=laenge, stangen=x["stangen"], gewicht=x["gewicht"], zuschnitte=x["zuschnitte"],
                staffeln=staffeln)


def nur_rohr(zeilen):
    """True: nur Rohrmaterial (keine Blech-, Zukauf-, Dreh-/Frästeile) – dann gehen nie Dateien mit (Patrick
    18.11.2026: bei Rohrmaterialanfragen nie Dateien mitschicken)."""
    return bool(zeilen) and all(z.get("art", "rohr") == "rohr" for z in zeilen)


ZEUGNISSE = {"2.2": "Werkszeugnis 2.2 nach EN 10204", "3.1": "Abnahmeprüfzeugnis 3.1 nach EN 10204",
             "3.2": "Abnahmeprüfzeugnis 3.2 nach EN 10204"}


def anforderungen(werkstoff, k, rohrart=None):
    """Anforderungen des Werkstoffs für die Anfrage (Stammdaten Werkstoffe, Spalten 'Anfrage: …', Rohrart ohne Naht
    bzw. „Naht innen geschabt“), '' = keine. rohrart: wirksame Rohrart (Angebot vor Werkstoff), None = des
    Werkstoffs."""
    w = k.werkstoffe.get(werkstoff) or {}
    teile = [ZEUGNISSE[w["anfrage_zeugnis"]]] if w.get("anfrage_zeugnis") in ZEUGNISSE else []
    if (w.get("anfrage_herkunft_eu") or "").strip().lower() == "ja":
        teile.append("Herkunft EU")
    if (w.get("anfrage_toleranz") or "").strip().lower() == "ja":
        teile.append("Maßtoleranzen nach Norm")
    ra = w.get("rohrart") if rohrart is None else rohrart
    if ra in OHNE_NAHT + (GESCHABT,):       # Rohrart aus den Werkstoffen (24.10.2026) bzw. dem Angebot (31.10.2026)
        teile.append(str(ra))
    return ", ".join(teile)


def _mm(w):
    return f"{kaufm_runden(w, 0):,.0f}".replace(",", ".")


def zuschnitt_text(z):
    """'je Stange geschnitten auf 5.950 + 5.950 mm' bzw. bei verschiedenen Zuschnitten 'davon 2 Stangen geschnitten
    auf …, 1 Stange geschnitten auf …'; '' ohne Zuschnitt."""
    muster = {}
    for m in z.get("zuschnitte") or ():
        muster[m] = muster.get(m, 0) + 1
    if not muster:
        return ""

    def laengen(m):
        gleich = {}
        for l in m:
            gleich[l] = gleich.get(l, 0) + 1
        return " + ".join(f"{n} x {_mm(l)}" if n > 1 else _mm(l) for l, n in gleich.items()) + " mm"
    if len(muster) == 1:
        return f"je Stange geschnitten auf {laengen(next(iter(muster)))}"
    return "davon " + ", ".join(f"{n} {'Stange' if n == 1 else 'Stangen'} geschnitten auf {laengen(m)}"
                                for m, n in sorted(muster.items(), key=lambda x: -x[1]))


def naht_text(z):
    """'Schweißnaht auf der Breitseite' bzw. '' ohne Nahtvorgabe der Lieferstange."""
    return f"Schweißnaht auf der {z['naht']}" if z.get("naht") in naht.NAHT_STANGE else ""


def zeile_block(z, k, stangen=None, zuschnitt=True, preis=None, artikel=False, als=None, staffel=True):
    """Zeile der Liste in der E-Mail: Materialzeile, darunter eingerückt Zuschnitt, Schweißnaht und Anforderungen;
    preis = gewählte Lieferantenantwort (Bestellung, Automationen 03.11.2026 8a): Zeile „Preis lt. Ihrem Angebot“.
    artikel = Artikelnummern nennen: bei Blech-/Zukaufteilen „für Artikel …“ (Positionen), bei Rohr NIE die Artikel
    des Kunden, sondern „Unsere Artikel-Nr. …“ des Einkaufsartikels aus dem ERP-Import (Patrick 30.11.2026).
    als = Menge als Stangen und/oder Gewicht (MENGE_ALS), staffel = Zeile „Staffelmengen: …“ (18.11.2026)."""
    if z.get("art") == "zukauf":        # Blech-, Zukauf-, Dreh-/Frästeil (Materialanfragen über Outlook, F1a)
        from .materialanfragen import artikel_text, zukauf_text
        zeilen = [f"- {zukauf_text(z, stangen)}"]
        if artikel and artikel_text(z):
            zeilen.append(f"  {artikel_text(z)}")
        return "\n".join(zeilen)
    zeilen = [f"- {zeile_text(z, k, stangen, als)}"]
    if staffel and preis is None and staffel_text(z, als):
        zeilen.append(f"  {staffel_text(z, als)}")
    if preis:
        from .lieferantenangebote import preis_text
        zeilen.append(f"  {preis_text(preis)}")
    if zuschnitt and zuschnitt_text(z):
        zeilen.append(f"  {zuschnitt_text(z)}")
    if naht_text(z):
        zeilen.append(f"  {naht_text(z)}")
    if z.get("anforderungen"):
        zeilen.append(f"  {z['anforderungen']}")
    if artikel and ek_text(z):
        zeilen.append(f"  {ek_text(z)}")
    return "\n".join(zeilen)


# ---------------------------------------------------------------------- EK-Artikelnummer (Patrick 30.11.2026)
# Bei Rohranfragen nie die Artikelnummer des Kundenartikels nennen, sondern – falls vorhanden – die Artikelnummer
# des Einkaufsartikels dieser Rohrabmessung aus dem ERP-Import (erp_preise.ek_artikelnummern).
def ek_text(z):
    """'Unsere Artikel-Nr.: 100234' zu einer Rohrzeile, '' ohne EK-Artikelnummer (nie die des Kundenartikels)."""
    nr = str(z.get("ek_artikelnr") or "").strip() if z.get("art", "rohr") == "rohr" else ""
    return f"Unsere Artikel-Nr.: {nr}" if nr else ""


def ek_eintragen(zeilen, nummern):
    """EK-Artikelnummer je Rohrzeile aus {(Profil, Werkstoff, Oberfläche): Nummer}; nur bei genau passender
    Oberfläche (eine andere Oberfläche ist ein anderer Einkaufsartikel, nie raten)."""
    for z in zeilen:
        if z.get("art", "rohr") == "rohr":
            z["ek_artikelnr"] = (nummern or {}).get((z.get("profil"), z.get("werkstoff"), z.get("oberflaeche") or ""),
                                                    "")
    return zeilen


def lieferanten(db_zeilen):
    """{Name: E-Mail} aus den Lieferanten (Zukaufartikel)."""
    return {z["name"]: (z.get("email") or "").strip() for z in db_zeilen if z.get("name")}


def _einst(einst, name):
    """Text einer Einstellung, leer = Vorgabe."""
    w = (einst or {}).get(name)
    return w if isinstance(w, str) and w.strip() else EINSTELLUNG[name].vorgabe


def absender(einst):
    """Briefkopf-Zeilen ohne die unveränderten Vorgaben."""
    return "\n".join(t for t in ((einst or {}).get(f"briefkopf_{i}") for i in (1, 2, 3, 4))
                     if t and t not in ("Firmenname", "Straße Nr.", "PLZ Ort", "Telefon / E-Mail"))


def signatur(einst):
    """Eigene Signatur (Einstellung, leer = Briefkopf) für die E-Mail-Datei und Outlook ohne Outlook-Signatur."""
    return ((einst or {}).get("anfrage_signatur") or "").strip() or absender(einst)


def outlook_signatur(einst):
    """True: Outlook setzt seine Standardsignatur, das Programm hängt keine eigene an."""
    return ((einst or {}).get("anfrage_outlook_signatur") or "ja").strip().lower() != "nein"


def _vorlage(text, werte):
    """Platzhalter {name} ersetzen; unbekannte bleiben stehen."""
    return re.sub(r"\{(\w+)\}", lambda m: str(werte[m.group(1)]) if m.group(1) in werte else m.group(0), text)


def _werte(kopf, einst, positionen=""):
    return dict(angebot=kopf.get("nummer") or "", kunde=kopf.get("kunde") or "", positionen=positionen,
                datum=date.today().strftime("%d.%m.%Y"), absender=absender(einst))


def betreff(kopf, einst=None, bestellung=False):
    return _vorlage(_einst(einst, "bestellung_betreff" if bestellung else "anfrage_betreff"),
                    _werte(kopf, einst)).strip()


def anschreiben(kopf, zeilen, einst, k, mengen=None, zuschnitt=None, preise=None):
    """Text der E-Mail aus der Vorlage (Einstellung anfrage_text), ohne Signatur. mengen = {Zeilenindex: Stangen}
    überschreibt die Anzahl, zuschnitt = Zeilenindizes mit Zuschnitt (None = alle, die einen haben). preise =
    {(Profil, Werkstoff): gewählte Lieferantenantwort} macht daraus die Bestellung (Vorlage bestellung_text, je Zeile
    der Preis lt. Angebot des Lieferanten)."""
    mengen = mengen or {}
    liste_ = "\n".join(zeile_block(z, k, mengen.get(i), zuschnitt is None or i in zuschnitt,
                                   (preise or {}).get((z.get("profil"), z.get("werkstoff"))))
                       for i, z in enumerate(zeilen))
    return _vorlage(_einst(einst, "bestellung_text" if preise is not None else "anfrage_text"),
                    _werte(kopf, einst, liste_))


def mit_signatur(text_, sig):
    return text_.rstrip() + (f"\n{sig}" if sig else "")


def text_html(text_):
    """Text als HTML (für das Einfügen vor die Outlook-Signatur)."""
    zeilen = "<br>\n".join(html.escape(z).replace("  ", "&nbsp;&nbsp;") for z in text_.split("\n"))
    return f'<div style="font-family:Calibri,Arial,sans-serif;font-size:11pt">{zeilen}<br><br></div>'


def eml(pfad, an, betreff_, text_, anhaenge=()):
    """E-Mail-Entwurf als .eml (X-Unsent: 1, öffnet in Outlook als neue E-Mail) mit Anhängen schreiben."""
    m = EmailMessage()
    m["To"] = an or ""
    m["Subject"] = betreff_
    m["Date"] = formatdate(localtime=True)
    m["X-Unsent"] = "1"
    m.set_content(text_)
    for a in anhaenge:
        a = Path(a)
        art = (mimetypes.guess_type(a.name)[0] or "application/octet-stream").split("/")
        m.add_attachment(a.read_bytes(), maintype=art[0], subtype=art[1], filename=a.name)
    Path(pfad).write_bytes(bytes(m))
    return Path(pfad)


# PowerShell: klassisches Outlook per COM, E-Mail nur anzeigen (Display), nie senden
OUTLOOK_PS = r"""
$ErrorActionPreference = 'Stop'
$d = Get-Content -Raw -Encoding UTF8 -LiteralPath $args[0] | ConvertFrom-Json
$o = New-Object -ComObject Outlook.Application
if ($d.antwort) {
    # Antwort auf die gespeicherte Anfrage-Mail (.msg): „Allen antworten“, der Verlauf bleibt darunter
    $orig = $o.Session.OpenSharedItem($d.antwort)
    $m = $orig.ReplyAll()
    if ($d.an) { $m.To = $d.an }
} else {
    $m = $o.CreateItem(0)
    $m.To = $d.an
}
$m.Subject = $d.betreff
foreach ($a in $d.anhaenge) { [void]$m.Attachments.Add($a) }
if ($d.signatur -or $d.antwort) {
    # Erst anzeigen: dabei setzt Outlook die Standardsignatur ein; der Text kommt davor
    $m.Display($false)
    $h = $m.HTMLBody
    $b = [regex]::Match($h, '(?is)<body[^>]*>')
    if ($b.Success) { $m.HTMLBody = $h.Insert($b.Index + $b.Length, $d.html) } else { $m.HTMLBody = $d.html + $h }
} else {
    $m.Body = $d.text
    $m.Display($false)
}
"""


def outlook_daten(an, betreff_, text_, anhaenge=(), signatur_=False, antwort=None):
    return dict(an=an or "", betreff=betreff_, text=text_, html=text_html(text_), signatur=bool(signatur_),
                anhaenge=[str(Path(a)) for a in anhaenge], antwort=str(Path(antwort)) if antwort else "")


def outlook_oeffnen(an, betreff_, text_, anhaenge=(), ausfuehren=None, signatur_=False, antwort=None):
    """E-Mail im klassischen Outlook anzeigen (nicht senden). signatur_ = True: Text vor die Standardsignatur von
    Outlook setzen. antwort = Pfad einer .msg: als „Allen antworten“ auf diese Mail (Text vor den Verlauf).
    ausfuehren(befehl) ersetzt subprocess.run (Tests). Ergebnis: (True, '') oder (False, Fehlertext)."""
    if ausfuehren is None and sys.platform != "win32":
        return False, "Outlook gibt es nur unter Windows."
    with tempfile.TemporaryDirectory() as tmp:
        skript, daten = Path(tmp) / "outlook.ps1", Path(tmp) / "mail.json"
        skript.write_text(OUTLOOK_PS, encoding="utf-8-sig")
        daten.write_text(json.dumps(outlook_daten(an, betreff_, text_, anhaenge, signatur_, antwort),
                                    ensure_ascii=False), encoding="utf-8")
        befehl = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(skript), str(daten)]
        try:
            if ausfuehren:
                r = ausfuehren(befehl)
            else:
                r = subprocess.run(befehl, capture_output=True, text=True, timeout=60,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as e:
            return False, str(e)
        if r.returncode != 0:
            return False, (r.stderr or r.stdout or "").strip()[:400] or f"Rückgabewert {r.returncode}"
    return True, ""
