"""Technisch korrekte Neuberechnung einer Ausführung aus der STEP (C-2026-007 P7, Freigabe Patrick 06.12.2026,
Empfehlungen E11a–E14a). Ohne Qt und ohne Datenbank.

Eine Alternative oder eine Ausführung im „Was wäre wenn“ mit anderer Wandstärke (gleiches Außenmaß) oder anderem
Werkstoff rechnet ihre technischen Felder (Enden, Konturen, Konturklassen, Schneidweg, Einstiche) aus der STEP-Messung
der Vorlage neu – mit demselben Abwicklungskern wie der Profilwechsel im Angebotsfenster (schneidweg.rechnen,
kontur_umstellen, ende_neu). Konturen bleiben in Lage und Form 100 % wie in der STEP (GRUNDREGEL): gerechnet werden nur
Längen, Klassen und Enden für den neuen Querschnitt; nichts wird skaliert oder verschoben.

Vorschau, Erstellen/Ändern einer Alternative und der Profilwechsel im Angebotsfenster nutzen dieselbe Funktion
technik_neu – damit rechnet die Vorschau per Bauart mit denselben Eingaben wie die gespeicherte Alternative
(gleicher Preis, gleiche Prüfsumme).

Winkel/U/C aus einer Messung mit Schenkeln (technik schenkel_mess) brauchen eine echte Neumessung der STEP-Datei
(Messprozess, Sekunden): die übergibt der Aufrufer als Funktion messen(quelle, eingaben, profil) -> dict(felder,
netz, text) oder None. Ohne messen (Vorschau, erster Durchgang) heißt der Zustand „Neuberechnung erforderlich“.
"""
import hashlib
import json

from . import rechnen, schneidweg
from .angebot import kein_laserteil

# Felder, die der Abwicklungskern bei einem Profilwechsel neu rechnet (wie angebot_fenster.PROFILWECHSEL_FELDER)
FELDER = ("schneidweg", "einstiche", "a_schnitt", "b_schnitt", "a_gerade", "b_gerade", "innen", "konturen",
          "kontur_grenzen", "klein_n", "klein_mm", "mittel_n", "mittel_mm", "gross_n", "gross_mm")

# Zustände (Auftrag P7, Abschnitt UI)
VOLLSTAENDIG = "vollstaendig"
NEU_AUFGEBAUT = "neu_aufgebaut"
UNVERAENDERT = "unveraendert"
NICHT_BERECHENBAR = "nicht_berechenbar"
NEU_NOETIG = "neu_noetig"
ZUSTAND_TEXT = {VOLLSTAENDIG: "Vollständig berechnet",
                NEU_AUFGEBAUT: "Geometrie erfolgreich neu aufgebaut",
                UNVERAENDERT: "Mit unveränderter Geometrie kalkuliert",
                NICHT_BERECHENBAR: "Technisch nicht berechenbar",
                NEU_NOETIG: "Neuberechnung erforderlich"}
# Hinweise des Abwicklungskerns, nach denen eine Kontur bzw. ein Ende die gemessene Länge behält (nicht übertragbar)
_NICHT_UEBERTRAGBAR = ("nicht umrechenbar", "nicht neu rechenbar")

_MERKER = {}          # Zwischenspeicher der Formelrechnung je Eingaben (Prüfsumme) – gleiche Eingaben, gleiches Ergebnis
_MERKER_MAX = 256


def _txt(w):
    return "" if w is None else str(w).strip()


def ist_step(p):
    """Position mit STEP-Messung (Quelle STEP-Import) und Laserbearbeitung."""
    e = schneidweg.lesen((p or {}).get("technik"))
    return bool(_txt((p or {}).get("technik"))) and e.get("quelle") == schneidweg.QUELLE_STEP and not kein_laserteil(p)


def _profil(pid, k):
    from . import optimierung as opt
    if not pid:
        return None
    pr = (k.profile.get(pid) if k else None) or opt.profil_aus_name(pid)
    return dict(pr, profil_id=pid) if pr else None


def profil_wirksam(p, kopf, k):
    """Profil der Position p mit dem wirksamen Außenradius (Radius des Angebots für Profil + Werkstoff, Aluminium 0)
    – wie der Profilwechsel im Angebotsfenster."""
    pid = p.get("profil_id")
    pr = _profil(pid, k)
    if pr and k and pid in k.profile:
        pr = rechnen.profil_im_angebot(pr, kopf, pid, p.get("werkstoff_id"), k)
    return pr


def _radius(p, kopf, k):
    pr = profil_wirksam(p, kopf, k)
    if not pr:
        return None
    r = schneidweg.mit_radius(pr, schneidweg.lesen(p.get("technik"))).get("r_aussen")
    return None if r in (None, "") else round(float(r), 4)


def betroffen(quelle, neu, kopf, k):
    """Muss die Ausführung neu die Technik der STEP rechnen? Ja bei anderem Profil (Wandstärke, gleiches Außenmaß)
    oder einem Werkstoff mit anderem wirksamen Außenradius (z. B. Aluminium scharfkantig). Ein anderer Werkstoff mit
    gleichem Radius ändert die Geometrie nicht: Dichte, Gewicht, Preis, Schneiddaten, Zeiten und Gas rechnet die
    Kalkulation ohnehin aus dem Werkstoff der Position."""
    if not ist_step(quelle):
        return False
    if _txt(neu.get("profil_id")) != _txt(quelle.get("profil_id")):
        return True
    if _txt(neu.get("werkstoff_id")) != _txt(quelle.get("werkstoff_id")):
        return _radius(neu, kopf, k) != _radius(quelle, kopf, k)
    return False


def _gemessen_mit_schenkeln(e, profil):
    mess = schneidweg._messprofil(e.get("schenkel_mess"))
    return bool(mess and e.get("step_datei") and profil and profil.get("form") == mess["form"])


def eingabe_summe(quelle, neu, kopf, k, tabellen=None):
    """Prüfsumme aller Eingaben der Neuberechnung (Technik und Felder der Vorlage, Profil, Werkstoff, Länge, Radius,
    Maschine, Abwicklungskern). Andere Summe = Neuberechnung erforderlich."""
    m = rechnen.maschine(kopf, k) or {}
    teile = dict(technik=_txt(quelle.get("technik")), felder={f: quelle.get(f) for f in FELDER},
                 profil=_txt(neu.get("profil_id")), werkstoff=_txt(neu.get("werkstoff_id")), laenge=neu.get("laenge"),
                 profil_stamm=profil_wirksam(neu, kopf, k), maschine=m, gewinde=_gewinde(tabellen), version=VERSION)
    return hashlib.sha256(json.dumps(teile, sort_keys=True, default=str).encode()).hexdigest()[:16]


VERSION = 1


def technik_neu(quelle, neu, kopf, k, tabellen, messen=None):
    """Technische Felder der Ausführung neu (Vorlage quelle mit STEP-Messung, Ausführung neu mit Profil, Werkstoff,
    Länge). Ergebnis dict(felder={Feld: Wert} für die Position, netz (neues 3D-Netz oder None), zustand, hinweise,
    summe). felder leer = Felder der Vorlage gelten. Schreibt nichts, ändert weder quelle noch neu."""
    out = dict(felder={}, netz=None, zustand=VOLLSTAENDIG, hinweise=[], summe=None)
    if _txt(neu.get("geometrie")) == "nur kalkuliert":
        return dict(out, zustand=NICHT_BERECHENBAR,
                    hinweise=["Anderes Außenmaß als die STEP: Konturen nur kalkuliert, technisch nicht aus der STEP "
                              "berechenbar (keine Skalierung)"])
    if not ist_step(quelle):
        return out
    profil = profil_wirksam(neu, kopf, k)
    if not profil:
        return dict(out, zustand=NICHT_BERECHENBAR, hinweise=[f"Profil {neu.get('profil_id')} unbekannt"])
    summe = eingabe_summe(quelle, neu, kopf, k, tabellen)
    out["summe"] = summe
    e = schneidweg.lesen(quelle.get("technik"))
    if _gemessen_mit_schenkeln(e, profil):
        if messen is None:
            return dict(out, zustand=NEU_NOETIG, hinweise=["STEP-Neumessung (Winkel/U mit Schenkeln) noch offen"])
        q = messen(quelle, e, _profil(neu.get("profil_id"), k))      # wie gezeichnet bzw. mit Stegen: Stammprofil
        if q:
            felder = dict(q["felder"])
            if felder.get("technik") and q.get("datei_summe"):     # Eingabestand der Neumessung (Copilot-Befund #856)
                t_neu = schneidweg.lesen(felder["technik"])
                t_neu["p7_eingaben"] = mess_summe(summe, q["datei_summe"], neu)
                felder["technik"] = json.dumps(t_neu, ensure_ascii=False)
            return dict(out, felder=felder, netz=q.get("netz"), zustand=NEU_AUFGEBAUT,
                        hinweise=[q.get("text") or "STEP neu gemessen"], text=q.get("text"),
                        schneidweg=q.get("schneidweg"))
    erg = _MERKER.get(summe)
    if erg is None:
        erg = _rechnen(quelle, neu, e, profil, kopf, k, tabellen)
        if len(_MERKER) >= _MERKER_MAX:
            _MERKER.clear()
        _MERKER[summe] = erg
    if erg["fehler"]:
        return dict(out, zustand=NICHT_BERECHENBAR, hinweise=list(erg["fehler"]))
    felder = {f: erg["felder"][f] for f in FELDER if f in erg["felder"]}
    hinweise = list(erg["hinweise"])
    zustand = UNVERAENDERT if any(t in h for h in hinweise for t in _NICHT_UEBERTRAGBAR) else NEU_AUFGEBAUT
    return dict(out, felder=json.loads(json.dumps(felder)), zustand=zustand, hinweise=hinweise,
                schneidweg=erg["schneidweg"])


def mess_summe(summe, datei_summe, neu):
    """Eingabestand einer STEP-Neumessung: Eingaben der Neuberechnung, Prüfsumme der STEP-Datei, Stückzahl."""
    return hashlib.sha256(json.dumps([summe, datei_summe, neu.get("stueck")], default=str).encode()).hexdigest()[:16]


def datei_summe(pfad):
    """SHA-256 einer STEP-Datei oder None (fehlt, nicht lesbar)."""
    from pathlib import Path
    try:
        return hashlib.sha256(Path(pfad).read_bytes()).hexdigest() if pfad else None
    except OSError:
        return None


def _enden_radius(e, profil, hinweise):
    """Anderer wirksamer Außenradius bei gleichem Querschnitt (Werkstoff, Radius im Angebot; Copilot-Befund #856):
    schneidweg.rechnen erkennt ihn an messprofil nicht (Form, Maße, Wand gleich) und behielte die gemessene Länge.
    Gemessene Enden deshalb mit ihrer STEP-Form für den neuen Radius rechnen (ende_neu); was nicht geht, behält die
    gemessene Länge mit Prüfhinweis."""
    pr = schneidweg.mit_radius(profil, e)
    for seite, titel in (("a", "Ende A"), ("b", "Ende B")):
        x = e.get(seite) or {}
        if not schneidweg._z(x.get("gemessen")) or schneidweg.anderes_profil(x, profil):
            continue                # nicht gemessen bzw. anderer Querschnitt: rechnet schneidweg.rechnen selbst neu
        neu = schneidweg.ende_neu(pr, x)
        if neu:
            e[seite] = dict(x, gemessen=round(neu[0], 2))
        else:
            hinweise.append(f"{titel}: Form {x.get('form') or '?'} für den neuen Außenradius nicht neu rechenbar: "
                            "gemessene Länge gilt, bitte prüfen")
    return e


def _rechnen(quelle, neu, e, profil, kopf, k, tabellen):
    m = rechnen.maschine(kopf, k)
    e, _ = schneidweg.aus_position(e, quelle, profil)
    hinweise_radius = []
    if _radius(neu, kopf, k) != _radius(quelle, kopf, k):
        e = _enden_radius(e, profil, hinweise_radius)
    erg = schneidweg.rechnen(e, profil, rechnen.kontur_regel(m, rechnen.wand_schneiden(profil)), _gewinde(tabellen), m,
                             laenge=neu.get("laenge"))
    return dict(felder=erg["felder"], hinweise=hinweise_radius + list(erg["hinweise"]), fehler=list(erg["fehler"]),
                schneidweg=erg["schneidweg"])


def _gewinde(tabellen):
    """[(Gewinde, Kernloch-Ø)] aus den Stammdaten (wie schneidweg_dialog.gewinde_liste, hier ohne Qt)."""
    return [(g["gewinde"], g["kernloch"]) for g in ((tabellen or {}).get("gewinde") or ())
            if g.get("gewinde") and isinstance(g.get("kernloch"), (int, float))] or None


def anwenden(quelle, neu, kopf, k, tabellen, messen=None):
    """Ausführung neu (dict) mit den technischen Feldern aus der STEP der Vorlage quelle: betroffen (Wand, Radius) =
    neu gerechnet, sonst die Felder der Vorlage (auch zurück auf die Ausführung der Vorlage oder bei anderem Außenmaß:
    Konturen der STEP nur kalkuliert). Ergebnis (Position, Ergebnis von technik_neu mit felder = alles, was die
    Position anders bekommt, quelle_netz = True: 3D-Netz der Vorlage gilt)."""
    leer = dict(felder={}, netz=None, zustand=VOLLSTAENDIG, hinweise=[], summe=None)
    if not ist_step(quelle):
        return neu, leer
    basis = {f: quelle.get(f) for f in FELDER + ("technik",)}
    if _txt(neu.get("geometrie")) == "nur kalkuliert" or betroffen(quelle, neu, kopf, k):
        t = technik_neu(quelle, neu, kopf, k, tabellen, messen)
    else:
        t = leer
    felder = dict(basis, **t["felder"])
    felder = {f: w for f, w in felder.items() if neu.get(f) != w}
    t = dict(t, felder=felder, quelle_netz=not t.get("netz") and _txt(neu.get("technik")) != _txt(quelle.get("technik")))
    return dict(neu, **felder), t


def zustand(quelle, alt, kopf, k, tabellen):
    """Zustand einer gespeicherten Alternative alt (Vorlage = Hauptposition quelle) ohne Neumessung: stimmen ihre
    technischen Felder mit der Neuberechnung aus den aktuellen Eingaben überein? Ergebnis (Zustand, Hinweise)."""
    if _txt(alt.get("geometrie")) == "nur kalkuliert" and ist_step(quelle):
        return NICHT_BERECHENBAR, ["Anderes Außenmaß als die STEP: Konturen nur kalkuliert"]
    if not betroffen(quelle, alt, kopf, k):
        return VOLLSTAENDIG, []
    e = schneidweg.lesen(quelle.get("technik"))
    profil = profil_wirksam(alt, kopf, k)
    if profil and _gemessen_mit_schenkeln(e, profil):
        # Eingabestand der Neumessung mit den aktuellen Eingaben (STEP-Datei, Profil, Maschine …) vergleichen
        t_alt = schneidweg.lesen(alt.get("technik"))
        ds = datei_summe(e.get("step_datei"))
        if ds is None:
            return NEU_NOETIG, ["STEP-Datei nicht erreichbar: Neumessung (Winkel/U) nicht prüfbar"]
        soll = mess_summe(eingabe_summe(quelle, alt, kopf, k, tabellen), ds, alt)
        if t_alt.get("p7_eingaben") == soll:
            return NEU_AUFGEBAUT, []
        return NEU_NOETIG, ["STEP-Neumessung (Winkel/U) fehlt oder Eingaben geändert"]
    t = technik_neu(quelle, alt, kopf, k, tabellen)
    if t["zustand"] in (NICHT_BERECHENBAR, NEU_NOETIG):
        return t["zustand"], t["hinweise"]
    if any(_gleich(alt.get(f), w) is False for f, w in t["felder"].items()):
        return NEU_NOETIG, ["Eingaben geändert (Profil, Werkstoff, Radius, Maschine oder STEP): technische Werte "
                            "neu berechnen"]
    return t["zustand"], t["hinweise"]


def _gleich(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 1e-9
    return _txt(a) == _txt(b)
