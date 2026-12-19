"""Angebots-Check vor dem Versand (Plan „Intelligenteres Programm“ A2, mit W7 aus „Arbeitsabläufe“): alle offenen
Punkte eines Angebots in einer Liste, laufend in der Übersicht und als eine Sammelrückfrage vor dem Angebots-PDF und
vor dem Vorgang „Verschickt“.

Ein Punkt ist ein Paar (Art, Text) wie bisher in rechnen.freigabe_punkte, dazu ziel (wohin „Hinspringen“ führt) und
details (z. B. betroffene Positionen). Arten: FEHLER blockiert (übergehen nur mit Begründung), WARNUNG fragt einmal,
HINWEIS informiert nur.

Ziele: pos:<Zeile>, kopf:<Feld>, kunde, fracht, optimieren, staffeln, preise, kalkulation, bohrungen, materialanfrage.
"""
import datetime

FEHLER, WARNUNG, HINWEIS = "FEHLER", "WARNUNG", "HINWEIS"
ARTEN = (FEHLER, WARNUNG, HINWEIS)
POSITIONEN_ZEIGEN = 6           # so viele Positionsnummern nennt ein Punkt, danach „…“


class Punkt(tuple):
    """(Art, Text) mit ziel und details; vergleicht und entpackt wie das Paar. aktion (K1, Patrick 08.11.2026): das
    Programm kann den Punkt selbst erledigen (Knopf „Erledigen“): 'optimieren', 'staffeln_rechnen' oder 'preise'."""

    def __new__(cls, art, text, ziel=None, details="", aktion=None):
        p = super().__new__(cls, (art, text))
        p.ziel, p.details, p.aktion = ziel, details, aktion
        return p

    @property
    def art(self):
        return self[0]

    @property
    def text(self):
        return self[1]


def _leer(v):
    return v is None or v == ""


def _zahl(w):
    return w if isinstance(w, (int, float)) and not isinstance(w, bool) else None


def _pos_liste(zeilen, positionen):
    """'Pos. 10, 20, 30 …' der Zeilen."""
    nr = [str(positionen[z].get("pos") or z + 1) for z in zeilen]
    return "Pos. " + ", ".join(nr[:POSITIONEN_ZEIGEN]) + (" …" if len(nr) > POSITIONEN_ZEIGEN else "")


def _n_pos(n):
    return f"{n} Position{'en' if n > 1 else ''}"


def _n_teile(n):
    return f"{n} Teil{'e' if n > 1 else ''}"


def punkte(kopf, positionen, status, stand, summen, staffeln_veraltet=0, gueltig_bis=None, heute=None, *,
           kalk_zeilen=None, kunde=None, preis_abweichung=(), mindestmarge=0, admin=False, laser_hinweise=(),
           staffel_widersprueche=(), plausibel=()):
    """Alle Punkte [Punkt], FEHLER zuerst. status = Status je Position, stand = Stand der Optimierung, summen =
    rechnen.kalkulation(...)[1], kalk_zeilen = deren Zeilen (Hinweise, Zukauf ohne EK je Position), kunde = Zeile des
    Kunden (None = nicht prüfen), preis_abweichung = rechnen.preisbasis_abweichung, mindestmarge = Anteil (0 = aus),
    admin = Marge mit Zahlen nennen (sonst ohne), laser_hinweise = rechnen.laser_hinweise (Werkstoff-Hinweise für den
    Rohrlaser, Patrick 24.10.2026 „5b“), staffel_widersprueche = ausgabe.staffel_widersprueche (Staffelpreise, die im
    Angebots-PDF dem Preis der Zeile widersprechen), plausibel = plausibel.punkte (Preis-Plausibilität, Plan C3)."""
    from .angebot import aktiv as position_aktiv
    from .rechnen import anbau_offen, bohrbild_offen, verschickt_abweichung
    from .stammdaten import zahl_als_text as zahl
    from . import fracht_angebot
    out = []
    aktiv = [i for i, p in enumerate(positionen) if position_aktiv(p)]
    st = {i: str(status[i] if i < len(status) else "") for i in aktiv}
    if not aktiv:
        out.append(Punkt(FEHLER, "keine Positionen"))
    from . import rechenpruefung    # ungültige Zahl im Ergebnis (NaN/∞): nie still ins Angebot (21.11.2026)
    rf = rechenpruefung.check_text(summen)
    if rf:
        out.append(Punkt(FEHLER, rf, "kalkulation"))
    if _leer(kopf.get("kunde")):
        out.append(Punkt(WARNUNG, "kein Kunde eingetragen", "kopf:kunde"))
    for text in summen.get("personal_hinweise") or ():      # Paket B Personal: mögliche Doppelzählung Bediener
        out.append(Punkt(HINWEIS, text, "kalkulation"))
    if stand != "aktuell":
        out.append(Punkt(WARNUNG, "Schnittplan nicht aktuell: wird vor dem Angebot neu optimiert", "optimieren",
                         aktion="optimieren"))
    for art in (FEHLER, WARNUNG):
        z = [i for i in aktiv if st[i].startswith(art)]
        if z:
            out.append(Punkt(art, f"{_n_pos(len(z))} mit {art} (siehe Meldungen)", f"pos:{z[0]}",
                             _pos_liste(z, positionen)))
    for pruefen, text, ziel in ((bohrbild_offen, "Bohrungen/Gewinde-Vorschlag ungeprüft", "bohrungen"),
                                (anbau_offen, "Anbauteile ungeprüft", None)):
        z = [i for i in aktiv if pruefen(positionen[i])]
        if z:      # Bohrungen: „Hinspringen“ öffnet das Fenster für alle (Plan Angebotsablauf V3), nur eine: die Zeile
            out.append(Punkt(WARNUNG, f"{_n_pos(len(z))}: {text}", ziel if ziel and len(z) > 1 else f"pos:{z[0]}",
                             _pos_liste(z, positionen)))
    # Gewindeerkennung G2 (18.12.2026): Gewinde der Position passt nicht zu ihren Bohrungen (nur Hinweis)
    from .gewinde import widersprueche
    wid = {i: widersprueche(positionen[i]) for i in aktiv}
    z = [i for i in aktiv if wid[i]]
    if z:
        out.append(Punkt(WARNUNG, f"{_n_pos(len(z))}: Gewinde passt nicht zur Bohrung im STEP",
                         "bohrungen" if len(z) > 1 else f"pos:{z[0]}",
                         _pos_liste(z, positionen) + "\n" + "\n".join(
                             f"Pos. {positionen[i].get('pos') or i + 1}: {wid[i][0]}" for i in z[:POSITIONEN_ZEIGEN])))
    # Plan Schweißbaugruppe Teil 2 (13.11.2026), A6: Schweißbaugruppen mit offenen Vorschlägen der Vorkalkulation
    # oder Zeiten aus ungeprüften Richtwerten; nur Hinweis, „Hinspringen“ öffnet die Baugruppe
    from . import baugruppe as _bg, vorkalk as _vk
    from .angebot import ist_baugruppe
    zb = [(i, _vk.offen(_bg.lesen(positionen[i].get("baugruppe")))) for i in aktiv if ist_baugruppe(positionen[i])
          and not _bg.daten_fehler(positionen[i].get("baugruppe"))]
    z = [i for i, n in zb if n]
    if z:
        out.append(Punkt(HINWEIS, f"{len(z)} Schweißbaugruppe{'n' if len(z) > 1 else ''}: "
                                  f"{sum(n for _, n in zb)} Vorschläge der Vorkalkulation offen (prüfen und bestätigen)",
                         f"bg:{z[0]}", _pos_liste(z, positionen)))
    z = [i for i, n in zb if not n and "Richtwert" in st[i]]
    if z:
        out.append(Punkt(HINWEIS, f"{len(z)} Schweißbaugruppe{'n' if len(z) > 1 else ''}: Schweißzeit aus "
                                  "ungeprüften Richtwerten (Kennwerte in den Stammdaten prüfen)",
                         f"bg:{z[0]}", _pos_liste(z, positionen)))
    # Editor 2.0 (19.11.2026): Zeit von Hand, deren Baugruppe sich seit der Vorgabe geändert hat (die Zeit bleibt)
    from . import bg_vorgabe as _bv
    z = [i for i, _ in zb if i < len(kalk_zeilen or ()) and _bv.pruefen(
        _bg.lesen(positionen[i].get("baugruppe")), (kalk_zeilen[i] or {}).get("bg_zeiten"))]
    if z:
        out.append(Punkt(HINWEIS, f"{len(z)} Schweißbaugruppe{'n' if len(z) > 1 else ''}: Zeit von Hand prüfen, die "
                                  "Baugruppe hat sich seit der Vorgabe geändert (die Zeit bleibt bestehen)",
                         f"bg:{z[0]}", _pos_liste(z, positionen)))
    # Fertigbarkeit beim STEP-Import (Laserhub-Vergleich L1, 20.11.2026): Konstruktionsregeln der Maschine verletzt
    # (Loch, Steg, Gravur, Länge, Hüllkreis); nur Hinweis, das Teil bleibt wie in der STEP
    from . import bauteil_analyse as _ba
    zf = []
    for i in aktiv:
        try:
            a = _ba.aus_position(positionen[i]) or {}
        except Exception:       # noqa: BLE001 – Check darf an alten Daten nie scheitern
            a = {}
        if (a.get("kennzahlen") or {}).get("fertigbar") is False:
            zf.append(i)
    if zf:
        out.append(Punkt(HINWEIS, f"{_n_pos(len(zf))}: Konstruktionsregel der Maschine nicht eingehalten (Loch, Steg, "
                                  "Gravur, Umfang, Einnietmutter, Länge oder Hüllkreis – Importanalyse)",
                         f"pos:{zf[0]}", _pos_liste(zf, positionen)))
    # Schneidtechnik XY je Position (247TailorSteel-Vergleich, 20.11.2026): Loch im Rundrohr höchstens 0,5 × Rohr-Ø
    from . import fertigbarkeit as _fb
    zx = []
    for i in aktiv:
        if _fb.technik_von(None, positionen[i]) != _fb.XY:
            continue
        try:
            zu_gross = _fb.xy_zu_gross(_ba.aus_position(positionen[i]))
        except Exception:       # noqa: BLE001 – Check darf an alten Daten nie scheitern
            zu_gross = []
        if zu_gross:
            zx.append(i)
    if zx:
        out.append(Punkt(HINWEIS, f"{_n_pos(len(zx))}: Schneidtechnik XY, aber Loch im Rundrohr größer als 0,5 × "
                                  "Rohr-Ø (zylindrisch nicht schneidbar – 2,5D wählen oder prüfen)", f"pos:{zx[0]}",
                         _pos_liste(zx, positionen)))
    # STEP-Merkmale „prüfen“/„nicht erkannt“ ohne Bestätigung (Wettbewerbsvergleich P0-3): nur Hinweis, die Position
    # meldet Fehler wie unbekanntes Profil selbst
    from . import step_pruefung
    zv = [i for i in aktiv if step_pruefung.vereinfacht(positionen[i])]
    if zv:        # L4 (Patrick 08.11.2026): Zeitlimit, nur Hüllmaß und Volumen
        out.append(Punkt(HINWEIS, f"{_n_teile(len(zv))} vereinfacht gemessen (Zeitlimit): Art und Maße prüfen",
                         "stepgelb:" + ",".join(map(str, zv)), _pos_liste(zv, positionen)))
    zg = [i for i in aktiv if i not in zv and step_pruefung.gelb_ungeprueft(positionen[i])]
    if zg:        # L4: gelb aus dem STEP-Import und nicht mit „Passt“ bestätigt; nur Hinweis, sperrt nichts
        out.append(Punkt(HINWEIS, f"{_n_teile(len(zg))} aus dem STEP-Import ungeprüft (gelb), z. B. "
                                  f"{step_pruefung.gelb_ungeprueft(positionen[zg[0]])[0]}",
                         "stepgelb:" + ",".join(map(str, zg)), _pos_liste(zg, positionen)))
    z = [i for i in aktiv if i not in zv and i not in zg and step_pruefung.offen(positionen[i])]
    if z:
        out.append(Punkt(HINWEIS, f"{_n_pos(len(z))}: STEP-Merkmale zu prüfen (z. B. "
                                  f"{', '.join(dict.fromkeys(x['merkmal'] for x in step_pruefung.offen(positionen[z[0]])))})",
                         f"pos:{z[0]}", _pos_liste(z, positionen)))
    from . import genauigkeit      # Plan 4.0 R4/F-3: Genauigkeitsklasse E (unsicher) nur als Hinweis, sperrt nichts
    z = [i for i in aktiv if genauigkeit.unsicher(positionen[i])]
    if z:
        out.append(Punkt(HINWEIS, f"{_n_pos(len(z))} mit Genauigkeit E (unsicher), z. B. "
                                  f"{genauigkeit.position_text(positionen[z[0]])}: Maße und Schneidweg prüfen",
                         f"pos:{z[0]}", _pos_liste(z, positionen)))
    from . import drehfraes_preis      # Dreh-/Frästeile mit Richtpreis als EK (03.11.2026): Fremdangebot einholen
    z = [i for i in aktiv if drehfraes_preis.ek_ist_richtpreis(positionen[i])]
    if z:
        out.append(Punkt(HINWEIS, f"{_n_pos(len(z))}: EK der Dreh-/Frästeile ist ein Richtpreis (Schätzung), "
                                  "Fremdangebot einholen", f"pos:{z[0]}", _pos_liste(z, positionen)))
    if kalk_zeilen is not None and stand == "aktuell":     # vorher meldet jede Position „kein Schnittplan“
        z = [i for i in aktiv if i < len(kalk_zeilen) and kalk_zeilen[i] and kalk_zeilen[i].get("hinweis")
             and not st[i].startswith((FEHLER, WARNUNG))]
        if z:
            out.append(Punkt(WARNUNG, f"{_n_pos(len(z))} mit Hinweis in der Kalkulation, z. B. "
                             f"„{kalk_zeilen[z[0]]['hinweis']}“", f"pos:{z[0]}", _pos_liste(z, positionen)))
    if kalk_zeilen is not None:
        z = [i for i in aktiv if i < len(kalk_zeilen) and kalk_zeilen[i] and kalk_zeilen[i].get("zukauf_fehlt")]
        if z:
            out.append(Punkt(WARNUNG, f"{_n_pos(len(z))}: Zukaufteil ohne Einkaufspreis", f"pos:{z[0]}",
                             _pos_liste(z, positionen)))
    if summen.get("fracht_fehler"):
        out.append(Punkt(WARNUNG, f"Fracht: {summen['fracht_fehler']}", "fracht",
                         "Das Angebot enthält dann keine Fracht." if fracht_angebot.auto(kopf) else ""))
    # Marge vom Warenwert (Patrick 26.10.2026, 3a; seit 21.11.2026 zentral in marge.py: was nach Rabatt, Rundung,
    # Mindestpreis und Preisschicht vom Warenwert ohne Fracht, Verpackung und Skonto bleibt)
    from . import marge as mg
    m = mg.marge(summen) if summen.get("gewinn") is not None and summen.get("selbst") is not None else None
    if mindestmarge and m is not None and m < mindestmarge - 1e-9:
        text = (f"Marge {zahl(100 * m, 1)} % unter der Mindestmarge {zahl(100 * mindestmarge, 1)} %"
                if admin else "Marge unter der Mindestmarge (Einstellungen)")
        out.append(Punkt(WARNUNG, text, "kalkulation"))
    for x in plausibel or ():
        if isinstance(x, Punkt):        # fertiger Punkt mit Ziel, Details und Aktion (z. B. Normteile, Preislücke)
            out.append(x)
            continue
        art, text, i = x
        out.append(Punkt(art, text, f"pos:{i}" if i is not None else "kalkulation"))
    if staffel_widersprueche:
        n = len(staffel_widersprueche)
        out.append(Punkt(WARNUNG, f"Staffelpreis widerspricht dem Angebotspreis ({n} Zeile{'n' if n > 1 else ''}): "
                         f"{staffel_widersprueche[0]}", "staffeln",
                         "Die Stufen rechnen mit eigenen Werten (z. B. Materialzuschlag). Der Kunde sieht beide Preise "
                         "untereinander; Stufe oder Angebotswerte angleichen. " + "; ".join(staffel_widersprueche[1:3])))
    if staffeln_veraltet:
        out.append(Punkt(WARNUNG, f"{staffeln_veraltet} Staffelstufe(n) veraltet oder nicht gerechnet: ohne Preis, "
                         "nicht im Angebot", "staffeln",
                         "Angelegte Staffeln rechnet das Programm nach Änderungen selbst neu (nicht im Lesemodus und bei "
                         "Angeboten anderer). Sonst Reiter Staffeln → „Staffelpreise rechnen“.",
                         aktion="staffeln_rechnen"))
    for h in laser_hinweise or ():
        z = [i for i in h["zeilen"] if i in st]
        if z:
            out.append(Punkt(HINWEIS, f"Werkstoff {h['werkstoff']}: {h['text']}", f"pos:{z[0]}",
                             _pos_liste(z, positionen)))
    if summen.get("mindestpreis_gilt"):
        out.append(Punkt(HINWEIS, f"Mindestauftragswert greift: Preis wurde auf {zahl(summen.get('verkauf'), 2)} € "
                         f"angehoben (+{zahl(summen.get('mindestpreis_anhebung') or 0, 2)} €)",
                         "kopf:mindestpreis_anwenden"))
    if preis_abweichung:
        n = len(preis_abweichung)
        out.append(Punkt(HINWEIS, f"Stammdaten seit dem Festschreiben geändert ({n} Wert{'e' if n > 1 else ''}): "
                         "„Aktuelle Preise übernehmen …“ rechnet mit den neuen", "preise",
                         "; ".join(preis_abweichung[:3]) + (" …" if n > 3 else ""), aktion="preise"))
    v = verschickt_abweichung(kopf.get("preisbasis"), summen.get("verkauf"))
    if v:
        out.append(Punkt(HINWEIS, v, "kalkulation"))
    from . import zusatz_global      # gleiche Leistung allgemein und an Positionen (23.11.2026)
    doppelt = zusatz_global.ueberschneidungen(kopf, positionen)
    if doppelt:
        out.append(Punkt(WARNUNG, f"Zusatzarbeit möglicherweise doppelt berechnet: {doppelt[0][0]}", "zusatzarbeiten",
                         zusatz_global.ueberschneidung_text(doppelt)))
    if kunde is not None and not _leer(kopf.get("kunde")) and _leer((kunde or {}).get("email")):
        out.append(Punkt(HINWEIS, "Kunde ohne E-Mail-Adresse", "kunde"))
    if _leer(kopf.get("lieferzeit_art")) and _leer(kopf.get("lieferzeit_zusatz")):
        out.append(Punkt(HINWEIS, "Lieferzeit leer (es gilt der Text der Bedingungen)", "kopf:lieferzeit"))
    if _leer(kopf.get("kundenreferenz")):
        out.append(Punkt(HINWEIS, "Kundenreferenz (Anfrage des Kunden) leer", "kopf:kundenreferenz"))
    if gueltig_bis and kopf.get("vorgang") == "Verschickt" and gueltig_bis < (heute or datetime.date.today()):
        out.append(Punkt(HINWEIS, f"Gültigkeit abgelaufen ({gueltig_bis.strftime('%d.%m.%Y')})"))
    return sorted(out, key=lambda p: ARTEN.index(p.art))


def erledigbar(liste):
    """K1: Punkte, die das Programm selbst erledigen kann (Knopf „Erledigen“)."""
    return [p for p in liste if getattr(p, "aktion", None)]


def offen(liste):
    """Punkte, die vor dem Versand eine Rückfrage auslösen (FEHLER, WARNUNG)."""
    return [p for p in liste if p.art != HINWEIS]


def blockiert(liste):
    return any(p.art == FEHLER for p in liste)


def versand_eintrag(liste, begruendung):
    """Was im Versandverlauf steht, wenn der Check übergangen wurde: {punkte, begruendung} oder None."""
    o = offen(liste)
    if not o:
        return None
    return dict(punkte=[f"{p.art}: {p.text}" for p in o], begruendung=(begruendung or "").strip() or None)
