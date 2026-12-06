"""Stufe der Staffel als eigenständiges Angebot (C-2026-005 P6-B, Patrick 06.12.2026, Freigabe „Alle Empfehlungen“).

Bis zum ersten kaufmännischen Vorgang ist eine Stufe eine Überlagerung des Hauptangebots (B+, staffeln.stufe_kontext).
„Als Einzelangebot erstellen“ macht daraus ein ECHTES Angebot mit der Nummer Hauptnummer + "-S2" (Kennung aus P6-A):
Kopf = Hauptangebot mit allen eigenen Werten der Stufe, Positionen mit den Mengen der Stufe, Materialpreise, Blech-/
Dreh-Fräs-Richtpreise und Fracht der Stufe. Danach gilt dafür die vorhandene Angebotskette (PDF, Check, Mail, Vorgang,
Auftrag, Fassungen) – keine zweite Angebotsarchitektur.

Sicherheit (Plan Kap. 5.1):
- Angelegt wird nur, wenn das Einzelangebot je Zeile (Position bzw. Satz) auf den Cent den Staffelpreis der Stufe hat;
  gerechnet wie ein Angebot (Fracht, rechnen.optimieren, rechnen.kalkulation, ausgabe.angebot – derselbe Weg wie der
  Austauschlauf der Alternativen).
- Sonderwerte „Erweitert“ der Staffel gibt es im Angebot nicht (E9): mit ihnen wird nichts angelegt, die Meldung nennt
  sie.
- Anlegen in EINER Transaktion (db.con.zusammen); das Hauptangebot wird nur gelesen (außer Kennungszähler und Eintrag
  im Versandverlauf).

Ohne Qt; Knöpfe in staffel_seite.py.
"""
import datetime
import json

from . import ausgabe, fracht_angebot, nummern, rechnen, staffeln
from .alternativen import haupt_von, ist_alternative
from .angebot import KOPF, POSITIONEN, aktiv as position_aktiv, ist_muster

CENT = 0.005 + 1e-9
STATUS = "Einzelangebot"            # staffel_stufen.status, sobald ein Einzelangebot erstellt ist
VERSAND_ART = "stufe_einzelangebot"  # Eintrag im Versandverlauf des Hauptangebots
BEAUFTRAGT_ART = "stufe_beauftragt"  # Hauptangebot: eine Stufe wurde beauftragt (P6-D)
HERKUNFT_ART = "stufe_herkunft"      # Einzelangebot: beauftragt als Stufe des Hauptangebots (P6-D)
# Spalten des Hauptangebots, die wie bei einer Kopie unverändert mitgehen (rechnen mit, sind aber nicht in KOPF)
ROH_MIT = ("laengenwahl", "naht_stangen", "radien", "rohrarten", "erp_preise", "preisbasis")
# Zusatzdaten des Hauptangebots, die NICHT ins Einzelangebot gehen (Verknüpfung zur Anfrage, E11)
ANFRAGE_ZUSATZ = ("anfrage_akte", "uebergabe_id")
_KOPF_NAMEN = tuple(f.name for f in KOPF)
_POS_NAMEN = tuple(f.name for f in POSITIONEN.felder)


class EinzelangebotFehler(ValueError):
    """Einzelangebot nicht möglich (Text für den Benutzer, ein Grund je Zeile)."""


def _leer(w):
    return w is None or (isinstance(w, str) and not w.strip())


def _z(w):
    return f"{w:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if isinstance(w, (int, float)) else "–"


# ------------------------------------------------------------------ Voraussetzungen (E9)
def hindernisse(kopf, stufe, mz):
    """Gründe, warum aus der Stufe kein Einzelangebot werden kann (leer = möglich)."""
    out = []
    if nummern.vorlaeufig((kopf or {}).get("nummer")):
        out.append("Das Hauptangebot hat noch eine vorläufige Nummer: erst die endgültige Nummer vergeben.")
    if (kopf or {}).get("abruf") not in (None, "", "nein"):
        out.append("Abruf-/Rahmenangebot: die Stufen sind Abrufmengen derselben Jahresmenge, kein eigenes Angebot.")
    if not mz:
        out.append("Die Stufe hat keine Menge.")
    if (stufe or {}).get("laenge_auto") == "ja":
        out.append("„Lieferlänge je Stufe wählen“ gibt es im Angebot nicht: in der Stufe ausschalten oder die "
                   "Lieferlänge im Hauptangebot wählen.")
    for n in staffeln.STAFFEL_EXTRA:
        if n in ("mat_art", "zukauf_ek", "preis_hand"):
            continue
        w = (stufe or {}).get(n)
        if n == "ruesten" and w in (None, "", staffeln.UMLEGEN):
            continue
        if not _leer(w):
            f = staffeln.STUFE_FELD.get(n) or staffeln.EINSTELLUNG_FELD.get(n)
            out.append(f"Sonderwert der Staffel „{f.titel if f else n}“ = {w}: gibt es im Angebot nicht. Bitte in "
                       "normale Werte (z. B. Gewinn, Angebotsaufschlag, Rabatt) übertragen oder entfernen.")
    for z in mz or ():
        for n in ("zukauf_ek", "preis_hand"):
            if not _leer(z.get(n)):
                out.append(f"Mengenzeile {staffeln.txt(z.get('schluessel'))}: „{staffeln.STUFE_FELD[n].titel}“ = "
                           f"{_z(z.get(n))} gibt es im Angebot nicht. Bitte entfernen.")
    return out


# ------------------------------------------------------------------ Inhalt
def _zeitbasis(haupt, kopf_neu, zeitbasis_vorgabe):
    """Zeitbasis des Hauptangebots; mit anderer Maschine der Stufe deren Werte (wie angebot_aendern)."""
    zb = haupt.get("zeitbasis")
    if isinstance(zb, dict) and kopf_neu.get("maschine") != haupt.get("maschine") and zeitbasis_vorgabe:
        zb = dict(zb, maschine=zeitbasis_vorgabe(kopf_neu.get("maschine"))["maschine"])
    return zb


def inhalt(haupt, alle_positionen, stufe, mz, k, tabellen, zeitbasis_vorgabe=None):
    """Kopf und Positionen des Einzelangebots (ohne Datenbank). haupt = db.angebot(Hauptangebot), alle_positionen =
    db.positionen(…, mit_alternativen=True). Ergebnis: dict(kopf, positionen=[(Quell-ID, Werte)], fracht_info)."""
    hauptliste = [p for p in alle_positionen if not ist_alternative(p)]
    k2 = staffeln.stufe_kontext(haupt, stufe)
    lauf, _ = staffeln.stufe_positionen(haupt, hauptliste, stufe, mz, k, tabellen)
    mengen = {}
    for z in mz:
        mengen.update(staffeln.szenario(staffeln.txt(z.get("schluessel")), z["menge"], hauptliste)[1])
    mp = staffeln.meterpreise(stufe)
    for i, p in enumerate(hauptliste):            # Richtpreise und Materialpreis der Stufe wie im Mengenlauf
        neu, _t = staffeln.blech_stand(p, mengen.get(i), tabellen.get("blech"))
        if neu is None:
            neu, _t = staffeln.drehfraes_stand(p, mengen.get(i), tabellen.get("drehfraes"),
                                               rechnen.rundung_kaufm(tabellen))
        if neu is not None:
            lauf[i]["zukauf"] = json.dumps(neu, ensure_ascii=False)
        if mp.get(staffeln.abmessung(lauf[i])) and not rechnen.beigestellt(lauf[i]):
            lauf[i]["preis_m"] = mp[staffeln.abmessung(lauf[i])]
    drin = {i for i, p in enumerate(hauptliste) if position_aktiv(p) and (i in mengen or ist_muster(p))}
    neu_von = {hauptliste[i]["id"]: lauf[i] for i in drin}
    positionen = []
    for p in alle_positionen:                     # Reihenfolge wie im Hauptangebot, Alternativen bei ihrer Position
        if ist_alternative(p):
            h = haupt_von(p, alle_positionen)
            if h is None or h["id"] not in neu_von:
                continue
            w = {n: p.get(n) for n in _POS_NAMEN}
            if p.get("stueck") == h.get("stueck"):
                w["stueck"] = neu_von[h["id"]].get("stueck")
            w["alt_ergebnis"] = None              # Austauschlauf mit der Menge des Einzelangebots neu
        elif p["id"] in neu_von:
            w = {n: neu_von[p["id"]].get(n) for n in _POS_NAMEN}
        else:
            continue
        positionen.append((p["id"], w))
    kopf = {n: k2.get(n) for n in _KOPF_NAMEN}
    kopf["zeitbasis"] = _zeitbasis(haupt, kopf, zeitbasis_vorgabe)
    # Verknüpfung zur Anfrage bleibt beim Hauptangebot (E11): der Versand einer Stufe erledigt sie nicht
    z = {n: w for n, w in (k2.get("zusatz") or {}).items() if n not in ANFRAGE_ZUSATZ} \
        if isinstance(k2.get("zusatz"), dict) else k2.get("zusatz")
    kopf["zusatz"] = z or None
    einzel = [w for _, w in positionen if not ist_alternative(w)]
    werte = [rechnen.position_werte(p, kopf, k, tabellen) if position_aktiv(p) else None for p in einzel]
    fi = fracht_angebot.stufe_details(kopf, einzel, werte)
    if fracht_angebot.modus(kopf) == fracht_angebot.BERECHNET and not fi["fehler"]:
        kopf["fracht"] = fi["betrag"]
    return dict(kopf=kopf, positionen=positionen, fracht_info=fi)


# ------------------------------------------------------------------ Rechnen und Gleichheit
def rechnen_einzel(kopf, positionen, k, tabellen, einst):
    """Einzelangebot wie ein Angebot rechnen (Fracht, optimieren, kalkulation, ausgabe.angebot). einst = Einstellungen
    ohne Angebotswerte (rechnen.einstellungen_fest). Ergebnis: dict(preise {Pos./Satz: Preis je Einheit}, netto,
    fehler)."""
    liste = [w for w in positionen if not ist_alternative(w)]
    einst = rechnen.einstellungen_angebot(kopf, einst)
    werte = [rechnen.position_werte(p, kopf, k, tabellen) if position_aktiv(p) else None for p in liste]
    fi = fracht_angebot.stufe_details(kopf, liste, werte)
    if fi["fehler"]:
        return dict(preise={}, netto=None, fehler=fi["fehler"])
    kopf2 = dict(kopf, fracht=fi["betrag"])
    erg = rechnen.optimieren(kopf2, liste, k, tabellen, einst)
    if erg.get("neue_profile"):
        from .stammdaten import kontext_aus
        k = kontext_aus({"profile": list(k.profile.values()) + erg["neue_profile"],
                         "werkstoffe": list(k.werkstoffe.values()), "maschinen": list(k.maschinen.values()),
                         "oberflaechen": list(k.oberflaechen.values())}, k.profilformen, k.kategorien)
    kopf2["ergebnis"] = erg
    kz, _summen = rechnen.kalkulation(kopf2, liste, erg, k, tabellen, einst)
    aus = ausgabe.angebot(kopf2, liste, kz, k, einst)
    preise = {}
    for z in aus["zeilen"]:
        if z.get("art") == "teil" and z.get("preis"):
            preise[staffeln.txt(z.get("pos"))] = z["preis"]
        elif z.get("art") == "satz":
            preise[staffeln.txt(z.get("satz"))] = z["preis"]
    return dict(preise=preise, netto=aus.get("netto"), fehler=None)


def stufe_preise(haupt, hauptliste, stufe, mz, k, tabellen, einst):
    """Staffelpreise der Stufe frisch gerechnet: {Pos./Satz: (Preis je Einheit, Hinweis)}."""
    e = rechnen.einstellungen_angebot(haupt, einst)
    st = dict(stufe, schluessel=None)
    zeilen = staffeln.rechnen_alle(haupt, hauptliste, [dict(z, stufe_id=stufe["id"]) for z in mz], k, tabellen, e,
                                   stufen_daten=[st])
    return {staffeln.txt(z.get("schluessel")): (z.get("preis_einheit"), z.get("hinweis")) for z in zeilen}


def abweichungen(soll, ist):
    """Zeilen, deren Preis im Einzelangebot nicht auf den Cent dem Staffelpreis entspricht (Texte)."""
    out = []
    for schl, (preis, hinweis) in sorted(soll.items()):
        if not isinstance(preis, (int, float)):
            out.append(f"{schl}: Staffel ohne Preis ({hinweis or 'nicht gerechnet'})")
            continue
        p = ist.get(schl)
        if not isinstance(p, (int, float)) or abs(p - preis) >= CENT:
            out.append(f"{schl}: Staffelpreis {_z(preis)} €, Einzelangebot {_z(p)} €")
    return out


def bezug(haupt, stufe, kennung, soll, jetzt=None, mz=(), positionen=()):
    """angebote.staffel_bezug des Einzelangebots (Verknüpfung über die Nummer, IDs je PC verschieden): dazu Mengen
    der Stufe [[Pos./Satz, Menge, Einheit]] (Zeile im PDF) und die Anfrage des Hauptangebots (nur Hinweis, E11)."""
    mengen = []
    for z in mz:
        schl = staffeln.txt(z.get("schluessel"))
        satz = staffeln.szenario(schl, z.get("menge") or 0, list(positionen))[0] if positionen else False
        mengen.append([schl, z.get("menge"), "Satz" if satz else "Stück"])
    akte = (haupt.get("zusatz") or {}).get("anfrage_akte") if isinstance(haupt.get("zusatz"), dict) else None
    return dict(haupt_nummer=haupt.get("nummer"), haupt_id=haupt.get("id"), stufe_id=stufe.get("id"),
                kennung=kennung, erstellt_am=jetzt or datetime.datetime.now().isoformat(timespec="seconds"),
                preis_stufe={s: p for s, (p, _h) in soll.items()}, mengen=mengen,
                **({"anfrage_akte": akte} if akte else {}))


def _menge_text(schl, menge, einheit, englisch=False):
    m = f"{int(menge):,}".replace(",", ".") if isinstance(menge, (int, float)) else str(menge or "")
    if einheit == "Satz":
        if englisch:
            return f"{m} set{'' if menge == 1 else 's'} {schl}"
        return f"{m} {'Satz' if menge == 1 else 'Sätze'} {schl}"
    return f"item {schl}: {m} pcs" if englisch else f"Pos. {schl}: {m} Stück"


def pdf_zeile(kopf, englisch=False):
    """Zeile unter dem Titel im PDF des Einzelangebots (P6-C): „Mengenstaffel S2 zu Angebot 2026-00042 (Pos. 10:
    72 Stück · 6 Sätze Rahmen)“; leer für jedes andere Angebot."""
    b = staffeln.bezug_lesen((kopf or {}).get("staffel_bezug"))
    if not b.get("haupt_nummer"):
        return ""
    mengen = " · ".join(_menge_text(*m[:3], englisch=englisch) for m in b.get("mengen") or () if len(m) >= 3)
    if englisch:
        t = f"Quantity break {b.get('kennung') or ''} to quotation {b['haupt_nummer']}"
    else:
        t = f"Mengenstaffel {b.get('kennung') or ''} zu Angebot {b['haupt_nummer']}"
    return t.replace("  ", " ") + (f" ({mengen})" if mengen else "")


def anfrage_hinweis(kopf):
    """Hinweis nach dem bestätigten Versand eines Einzelangebots (E11): die Anfrage des Hauptangebots bleibt offen."""
    b = staffeln.bezug_lesen((kopf or {}).get("staffel_bezug"))
    akte = b.get("anfrage_akte")
    if not b.get("haupt_nummer") or not akte:
        return ""
    nr = ", ".join(akte) if isinstance(akte, list) else str(akte)
    return (f"Anfrage {nr} gehört zum Hauptangebot {b['haupt_nummer']} und bleibt offen (Einzelangebot einer Stufe "
            "erledigt sie nicht).")


def versand_text(v):
    """Zeile im Versandverlauf für die Einträge VERSAND_ART, BEAUFTRAGT_ART (Hauptangebot) und HERKUNFT_ART
    (Einzelangebot)."""
    from .ausgabe import datum_text
    d = datum_text(v.get("datum"))
    auftrag = f" (Auftrag {v['auftragsnr']})" if v.get("auftragsnr") else ""
    if v.get("art") == BEAUFTRAGT_ART:
        return f"{d}: Staffel {v.get('kennung') or ''} beauftragt{auftrag} – Einzelangebot {v.get('nummer') or ''}"
    if v.get("art") == HERKUNFT_ART:
        return f"{d}: beauftragt als Staffel {v.get('kennung') or ''} von Angebot {v.get('haupt_nummer') or ''}{auftrag}"
    was = "Neue Fassung" if v.get("fassung") else "Einzelangebot"
    return f"{d}: {was} {v.get('nummer') or ''} aus Stufe {v.get('kennung') or ''} erstellt"


def beauftragte_stufen(db, kopf):
    """Andere schon beauftragte Einzelangebote desselben Hauptangebots (gültige Fassungen) für das Einzelangebot kopf:
    [dict(id, nummer, kennung, auftragsnr)]; leer für jedes andere Angebot (P6-D, E11)."""
    b = staffeln.bezug_lesen((kopf or {}).get("staffel_bezug"))
    if not b.get("haupt_nummer"):
        return []
    r = db.con.execute("SELECT id FROM angebote WHERE nummer=?", (b["haupt_nummer"],)).fetchone()
    if not r:
        return []
    out = []
    for e in db.staffel_einzelangebote(r[0]):
        if e["id"] != kopf.get("id") and e.get("vorgang") == "Beauftragt" and not e.get("ersetzt_durch") \
                and e.get("kennung") != b.get("kennung"):
            out.append(dict(id=e["id"], nummer=e["nummer"], kennung=e["kennung"],
                            auftragsnr=(db.angebot(e["id"]) or {}).get("auftragsnr")))
    return out


def zweite_stufe_frage(kopf, andere):
    """Rückfrage vor dem Beauftragen einer weiteren Stufe (E11: Teilauftrag möglich)."""
    b = staffeln.bezug_lesen((kopf or {}).get("staffel_bezug"))
    schon = ", ".join(f"{e['kennung']} ({e['nummer']}" + (f", Auftrag {e['auftragsnr']}" if e.get("auftragsnr") else "")
                      + ")" for e in andere)
    return (f"Vom Angebot {b.get('haupt_nummer')} ist schon die Staffel {schon} beauftragt. Wirklich zusätzlich "
            f"{b.get('kennung')} beauftragen (Teilauftrag)?")


def ist_einzelangebot(kopf):
    """True für das Einzelangebot einer Stufe (angebote.staffel_bezug mit Hauptnummer)."""
    return bool(staffeln.bezug_lesen((kopf or {}).get("staffel_bezug")).get("haupt_nummer"))


# ------------------------------------------------------------------ Ablauf mit der Datenbank
def aktuelles(db, haupt_id, stufe_id):
    """Gültiges (nicht ersetztes) Einzelangebot der Stufe: dict(id, nummer, vorgang, ersetzt_durch) oder None."""
    for e in db.staffel_einzelangebote(haupt_id):
        if e["stufe_id"] == stufe_id and not e.get("ersetzt_durch"):
            return e
    return None


def erstellen(db, haupt_id, stufe_id, k, tabellen, einst, neue_fassung=False):
    """„Als Einzelangebot erstellen“ bzw. „Neue Fassung aus Stufe“ (neue_fassung=True): prüft alles, rechnet das
    Einzelangebot, vergleicht auf den Cent und legt es in einer Transaktion an. k, tabellen = gültige Stammdaten des
    Hauptangebots (rechnen.preisbasis_anwenden), einst = rechnen.einstellungen_fest. Ergebnis: ID des neuen Angebots.
    EinzelangebotFehler mit allen Gründen, wenn nichts angelegt wurde."""
    haupt = db.angebot(haupt_id)
    stufe = next((s for s in db.staffel_stufen(haupt_id) if s["id"] == stufe_id), None)
    if haupt is None or stufe is None:
        raise EinzelangebotFehler("Hauptangebot oder Stufe gibt es nicht mehr.")
    mz = [z for z in db.staffeln(haupt_id) if z.get("stufe_id") == stufe_id]
    alt = aktuelles(db, haupt_id, stufe_id)
    if alt and not neue_fassung:
        raise EinzelangebotFehler(f"Die Stufe hat schon das Einzelangebot {alt['nummer']}.")
    if neue_fassung and not alt:
        raise EinzelangebotFehler("Die Stufe hat noch kein Einzelangebot.")
    gruende = hindernisse(haupt, stufe, mz)
    if gruende:
        raise EinzelangebotFehler("\n".join(gruende))
    alle = db.positionen(haupt_id, mit_alternativen=True)
    hauptliste = [p for p in alle if not ist_alternative(p)]
    soll = stufe_preise(haupt, hauptliste, stufe, mz, k, tabellen, einst)
    neu = inhalt(haupt, alle, stufe, mz, k, tabellen, db.zeitbasis_vorgabe)
    if neu["fracht_info"]["fehler"]:
        raise EinzelangebotFehler(neu["fracht_info"]["fehler"])
    ist = rechnen_einzel(neu["kopf"], [w for _, w in neu["positionen"]], k, tabellen, einst)
    gruende = [ist["fehler"]] if ist["fehler"] else abweichungen(soll, ist["preise"])
    if gruende:
        raise EinzelangebotFehler("Preis des Einzelangebots ≠ Staffelpreis, nichts angelegt:\n" + "\n".join(gruende))
    neu_id = db.staffel_einzelangebot_anlegen(haupt_id, stufe_id, neu["kopf"], neu["positionen"],
                                              bezug(haupt, stufe, None, soll, mz=mz, positionen=hauptliste), ROH_MIT,
                                              fassung_von=alt["id"] if neue_fassung else None)
    if isinstance(ist.get("netto"), (int, float)):   # Netto für Liste und Auswertungen (P6-F), bis es geöffnet wird
        db.kennzahlen_merken(neu_id, round(ist["netto"], 2), "offen")
    return neu_id


def haupt_geaendert(db, einzel_id):
    """Hinweis, wenn das Hauptangebot seit dem Erstellen des Einzelangebots geändert wurde (Text) oder None."""
    e = db.angebot(einzel_id) or {}
    b = staffeln.bezug_lesen(e.get("staffel_bezug"))
    h = db.angebot(b.get("haupt_id")) if b.get("haupt_id") else None
    if not h or h.get("nummer") != b.get("haupt_nummer"):
        return None
    if str(h.get("geaendert") or "") > str(b.get("erstellt_am") or ""):
        return (f"Das Hauptangebot {h['nummer']} wurde nach dem Erstellen von {e.get('nummer')} geändert. Das "
                "Einzelangebot bleibt unverändert; „Neue Fassung aus Stufe“ übernimmt den neuen Stand.")
    return None


def auftrag_konflikt(db, angebot_ids):
    """Schutz gegen versehentliche Übernahme mehrerer Stufen in EINEN Auftrag (P6-D): Text, wenn unter den Angeboten
    zwei Einzelangebote desselben Hauptangebots oder ein Hauptangebot mit einem seiner Einzelangebote sind; sonst ""."""
    je = {}
    nummern = {}
    for i in angebot_ids or ():
        a = db.angebot(i) or {}
        nummern[a.get("nummer")] = a
        b = staffeln.bezug_lesen(a.get("staffel_bezug"))
        if b.get("haupt_nummer"):
            je.setdefault(b["haupt_nummer"], []).append(a.get("nummer"))
    for haupt, liste in je.items():
        if len(liste) > 1:
            return (f"{', '.join(liste)} sind Stufen desselben Angebots {haupt}: je Auftrag nur eine Stufe. Bitte "
                    "einzeln übernehmen.")
        if haupt in nummern:
            return (f"{liste[0]} ist eine Stufe von {haupt}: Hauptangebot und Stufe nicht im selben Auftrag "
                    "(sonst doppelte Mengen).")
    return ""


# ------------------------------------------------------------------ Auswertungen: ein Vorgang (P6-F)
_RANG = {"Entwurf": 0, "": 0, None: 0, "Verschickt": 1, "Beauftragt": 2}


def _haupt_nummer(z):
    return staffeln.bezug_lesen(z.get("staffel_bezug") or z.get("staffel")).get("haupt_nummer")


def ein_vorgang(zeilen):
    """Angebotszeilen für Auswertungen (Trefferquote, Auftragseingang, Pipeline): ein Hauptangebot und die
    Einzelangebote seiner Stufen zählen als EIN Vorgang (C-2026-005 P6-F). Die Einzelangebote fallen weg, wenn ihr
    Hauptangebot in zeilen steht; das Hauptangebot gilt dann als beauftragt, sobald eine Stufe beauftragt ist, mit
    der Summe der beauftragten Stufen als Netto (statt des Hauptangebots), bzw. als verschickt, wenn nur eine Stufe
    verschickt ist. Ohne Einzelangebote: dieselben Zeilen (dieselben Objekte). Zeilen ohne Nummer bleiben."""
    haupt = {z.get("nummer"): z for z in zeilen if z.get("nummer") and not _haupt_nummer(z)}
    einzel, out = {}, []
    for z in zeilen:
        h = _haupt_nummer(z)
        if h and h in haupt:
            einzel.setdefault(h, []).append(z)
        else:
            out.append(z)
    if not einzel:
        return list(zeilen)
    neu = {}
    for h, es in einzel.items():
        H = haupt[h]
        es = [e for e in es if not e.get("ersetzt_durch")]
        auftrag = [e for e in es if e.get("vorgang") == "Beauftragt"]
        if auftrag:
            werte = dict(vorgang="Beauftragt", auftragsnr=auftrag[0].get("auftragsnr") or H.get("auftragsnr"),
                         staffel_auftraege=len(auftrag))
            # Netto = Summe der beauftragten Stufen; fehlt es bei einer, ist es unbekannt (nie das des Hauptangebots)
            werte["vk_netto"] = (sum(e["vk_netto"] for e in auftrag)
                                 if all(isinstance(e.get("vk_netto"), (int, float)) for e in auftrag) else None)
            werte["vk_gewinn"] = auftrag[0].get("vk_gewinn") if len(auftrag) == 1 else None
            if len(auftrag) == 1 and "nachkalkulation" in auftrag[0]:
                werte["nachkalkulation"] = auftrag[0]["nachkalkulation"]
            neu[id(H)] = dict(H, **werte)
        elif _RANG.get(H.get("vorgang"), 0) < 1 and any(e.get("vorgang") == "Verschickt" for e in es):
            neu[id(H)] = dict(H, vorgang="Verschickt")
    return [neu.get(id(z), z) for z in out]
