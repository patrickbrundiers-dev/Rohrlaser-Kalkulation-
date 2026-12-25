"""Rechnungen eines Angebots: Positionswerte und Status, Stangenoptimierung, Schnittplan, Kalkulation.

Positionswerte und Status, Schnittplan, Stangenbelegung, Auswertung und Kalkulation. Die Optimierung
selbst steht in optimierung.py; tests/test_abnahme.py rechnet die Ergebnisse unabhängig nach.

Eingaben: kopf (dict: maschine, stange, …), positionen (Liste von dicts, Reihenfolge = Zeilen im
Angebot), k (stammdaten.Kontext), tabellen (dict mit 'preise', 'schneiddaten', 'gewinde' und
'zusatzarbeiten': Zeilen; fehlen die Zusatzarbeiten, gibt es keine).
"""
import contextlib
import copy
import dataclasses
import hashlib
import math
import json
import re
import threading

from .stammdaten import (GAS_VORGABEN, GASE, LUFT, NUR_FASER, TEUERUNG_ARTEN, TEUERUNG_PROZENT, co2_maschine, OHNE_NAHT, ROH, ROHRARTEN, SATZ_MASCHINE, SCHRITT_SATZ, SCHRITTE_FEST, ZEITARTEN, ZEITEINHEITEN, ZUSATZ_EINHEIT, flaeche_berechnet,
                         flaeche_wirksam, huellkreis, wand_schneiden)
from . import fertigungsregeln, optimierung as opt
from . import dauermerker, diagnose, einstechen, kalk_mehr, rechenmerker, tempo, zusatz_mehr
from .angebot import KUNDENMATERIAL, aktiv as position_aktiv, ist_alternative, ist_baugruppe, ist_muster, \
    ist_zukaufteil, kein_laserteil
from .stammdaten import MUSTER_ZEILE
from . import fracht_angebot
from . import (abruf, anbau, baugruppe, bg_mengen, bg_prozess, dfm, dreid, dynamik, geometrie, naht, parallel, rp_profile,
               qualitaet, stangenende, virtuell, zeit_zusatz, zeitbild, zukauf)
from . import zusatz_formel
from .zahlen import ist_zahl as _zahl  # Audit 26.11.2026 R-01: gemeinsame Hilfsfunktion

EPS = opt.EPS


# ------------------------------------------------------------------ Merker (Performance-Update 10.11.2026)
# Während eines Neuladens bzw. einer Kalkulation ändern sich die Eingaben nicht: reine Rechnungen (Positionswerte,
# Schneiddaten, Stangenpreis) gelten dann je Eingabe-Objekt einmal. Schlüssel sind die id() der Eingaben; der Merker
# hält die Objekte fest, damit keine id während des Laufs neu vergeben wird. Je Thread eigener Merker (Hintergrund-
# Läufe teilen nichts). Ohne aktiven Merker rechnet alles wie bisher.
_MERKER = threading.local()


@contextlib.contextmanager
def merker():
    """Zwischenergebnisse für die Dauer des with-Blocks merken (verschachtelt: der äußere gilt)."""
    if getattr(_MERKER, "werte", None) is not None:
        yield
        return
    _MERKER.werte, _MERKER.halten = {}, []
    try:
        yield
    finally:
        _MERKER.werte = _MERKER.halten = None


def _gemerkt(schluessel, halten, rechne):
    werte = getattr(_MERKER, "werte", None)
    if werte is None:
        return rechne()
    try:
        v = werte[schluessel]
        diagnose.merker_zaehlen(schluessel[0] if type(schluessel) is tuple else "Wert", True)
        return v
    except KeyError:
        pass
    except TypeError:           # Schlüssel nicht hashbar (z. B. Liste aus einem gespeicherten Ergebnis): rechnen
        return rechne()
    diagnose.merker_zaehlen(schluessel[0] if type(schluessel) is tuple else "Wert", False)
    v = werte[schluessel] = rechne()
    _MERKER.halten.append(halten)
    return v


_UNVERAENDERLICH = (str, int, float, bool, type(None), bytes, complex)


def kopie(x, memo=None):
    """Tiefe Kopie wie copy.deepcopy (gleiche Werte, gleiche Mehrfach-Verweise), für dict/list/tuple/set aus
    Zahlen und Texten aber ohne deren Umweg über __deepcopy__ – etwa doppelt so schnell (Kalkulationsergebnisse)."""
    if isinstance(x, _UNVERAENDERLICH):
        return x
    if memo is None:
        memo = {}
    i = id(x)
    if i in memo:
        return memo[i]
    t = type(x)
    if t is dict:
        y = memo[i] = {}
        for k_, v in x.items():
            y[k_ if isinstance(k_, _UNVERAENDERLICH) else kopie(k_, memo)] = \
                v if isinstance(v, _UNVERAENDERLICH) else kopie(v, memo)
        return y
    if t is list:
        y = memo[i] = []
        y.extend(v if isinstance(v, _UNVERAENDERLICH) else kopie(v, memo) for v in x)
        return y
    if t is tuple:
        y = tuple(v if isinstance(v, _UNVERAENDERLICH) else kopie(v, memo) for v in x)
        if i in memo:           # Verweis auf sich selbst im Inneren: wie deepcopy
            return memo[i]
        memo[i] = y
        return y
    y = memo[i] = copy.deepcopy(x)       # alles andere (Mengen, eigene Klassen) wie bisher
    return y
ZEILE0 = 13   # Teil.zeile = ZEILE0 + Index der Position (so stehen sie in gespeicherten Ergebnissen)


def _n(v):
    """Zahl oder 0."""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def _leer(v):
    return v is None or v == ""


def schluessel(p, i):
    """Bezug eines eingeplanten Teils auf seine Position: Datenbank-ID, sonst Zeilenindex."""
    return f"id{p['id']}" if p.get("id") is not None else f"ix{i}"


def maschine(kopf, k):
    return k.maschinen.get(kopf.get("maschine"))


# ------------------------------------------------------------------ Maschine je Position (MACH-006, Variante B)
def maschine_abweichend(p, kopf):
    """Maschinen-ID der Position, wenn sie von der des Angebotskopfs abweicht, sonst None (Patrick 13.11.2026)."""
    m = (p or {}).get("maschine")
    return m if not _leer(m) and m != (kopf or {}).get("maschine") else None


def maschine_gruppe(g, m, k):
    """Maschinenzeile einer Optimierungsgruppe: die abweichende Maschine der Gruppe (MACH-006), sonst m (Kopf)."""
    return ((k.maschinen.get(g.maschine) if k is not None else None) or m) if getattr(g, "maschine", "") else m


def kopf_von(p, kopf):
    """Angebotskopf, mit dem eine Position rechnet: bei abweichender Maschine eine Kopie mit dieser Maschine
    (Schneiddaten, Stundensätze, Maschinengrenzen), sonst der Kopf selbst."""
    m = maschine_abweichend(p, kopf)
    return dict(kopf, maschine=m) if m else kopf


def maschinen_im_angebot(kopf, positionen):
    """Eingesetzte Maschinen: die des Kopfs zuerst, dann die abweichenden in der Reihenfolge der Positionen."""
    out = [kopf.get("maschine")]
    for p in positionen:
        m = maschine_abweichend(p, kopf)
        if m and m not in out:
            out.append(m)
    return out


class GruppeMaschine(tuple):
    """Gruppenschlüssel (Profil, Werkstoff, Oberfläche, Stangenlänge[, Kunde][, Muster]) einer Gruppe auf einer vom
    Angebotskopf abweichenden Maschine: liest sich wie der Schlüssel (Index, Länge, Teile), ist aber nur gleich
    demselben Schlüssel derselben Maschine. So bleiben alle Schlüssel ohne abweichende Maschine wie bisher."""
    def __new__(cls, gr, maschine):
        t = super().__new__(cls, gr)
        t.maschine = maschine
        return t

    def __eq__(self, other):
        return isinstance(other, GruppeMaschine) and other.maschine == self.maschine and tuple.__eq__(self, other)

    def __ne__(self, other):
        return not self.__eq__(other)

    def __hash__(self):
        return hash((tuple(self), "Maschine", self.maschine))

    def __repr__(self):
        return f"{tuple.__repr__(self)}@{self.maschine}"


def _mit_maschine(gr, m):
    return GruppeMaschine(gr, m) if m else gr


def stange_wirksam(p, kopf):
    """Angebot Q: abweichende Stangenlänge der Position, sonst Standard aus dem Kopf."""
    return p.get("stange") if not _leer(p.get("stange")) else kopf.get("stange")


def nutz_lang(p, kopf, k, tabellen, m, w):
    """Größte Nutzlänge, auf die die Optimierung für die Position ausweichen kann, wenn das Teil nicht auf die
    Stangenlänge passt (Patrick 28.10.2026): längste von Hand vorgegebene Stange (stangen_vorgabe), sonst die
    längste ladbare längere Lieferlänge (ausweich_laengen); None = keine."""
    pid, wst = p.get("profil_id"), p.get("werkstoff_id")
    gr = (pid, wst, oberflaeche_von(p), w["stange"]) + (("Kunde",) if beigestellt(p) else ())
    vorrat = stangen_vorgabe(kopf, gr, (m or {}).get("max_stange"))
    if vorrat:
        lang = vorrat[0][0]
    elif beigestellt(p):
        return None
    else:
        lang = max((lb for _, lb in ausweich_laengen(pid, wst, w["stange"], k, tabellen, m)), default=None)
    return lang - w["end"] - w["greif"] if lang is not None else None


def oberflaeche_von(p):
    """Oberfläche einer Position; leer und 'roh' sind gleich ('')."""
    o = str(p.get("oberflaeche") or "").strip()
    return "" if o.lower() == ROH else o


def beigestellt(p):
    """True, wenn der Kunde das Material der Position beistellt (Spalte Material: Kunde beigestellt)."""
    return (p or {}).get("material_herkunft") == KUNDENMATERIAL


MUSTER = "Muster"      # letzter Teil des Gruppenschlüssels von Musterteilen (eigener Fertigungslauf)


def gruppe_von(p, kopf):
    """Stangengruppe einer Position: (Profil, Werkstoff, Oberfläche, Stangenlänge), bei Kundenmaterial zusätzlich
    'Kunde' (eigenes und beigestelltes Material nie auf einer Stange), bei Musterteilen zuletzt 'Muster' (eigener
    Lauf, nie mit Serienteilen auf einer Stange; Patrick 28.10.2026)."""
    return _mit_maschine((p.get("profil_id"), p.get("werkstoff_id"), oberflaeche_von(p), stange_wirksam(p, kopf))
                         + (("Kunde",) if beigestellt(p) else ()) + ((MUSTER,) if ist_muster(p) else ()),
                         maschine_abweichend(p, kopf))


def ohne_muster(gr):
    """Gruppenschlüssel ohne die Kennung 'Muster' (gleicher Materialpreis wie die Serie)."""
    return tuple(gr[:-1]) if gr and gr[-1] == MUSTER else tuple(gr)


def gruppe_einheitlich(gr):
    """Gruppe in der Schreibweise von material_abmessungen: Beistellung als 'Kunde', 'Muster' bleibt zuletzt."""
    mu = len(gr) > 4 and gr[-1] == MUSTER
    return tuple(gr[:4]) + (("Kunde",) if gr[4:len(gr) - mu] else ()) + ((MUSTER,) if mu else ())


def gruppe_der_stange(s):
    """Stangengruppe einer Stange oder Auswertungszeile (gespeicherte Ergebnisse ohne Oberfläche = roh, ohne
    Beistellung = eigenes Material). Mit einer anderen Lieferlänge geplante Stangen gehören zur Gruppe ihrer
    Positionen (grundlaenge)."""
    return _mit_maschine((s["profil"], s["werkstoff"], s.get("oberflaeche") or "", s.get("grundlaenge") or s["stange"])
                         + ((s["beistellung"],) if s.get("beistellung") else ()) + ((MUSTER,) if s.get("muster") else ()),
                         s.get("maschine") or None)


def beladungen(stangen):
    """Anzahl Beladungen der Maschine: je Stange eine, je zugeschnittener Lieferstange eine je Werkstück."""
    return sum(len(s.get("werkstuecke") or [None]) for s in stangen)


def beladungen_sn(stangen):
    """Beladungen mit mindestens einem Teil mit fester Schweißnaht-Lage (Naht ausrichten): sie rechnen mit dem
    Stangenwechsel SN der Maschine. Bei zugeschnittenen Lieferstangen zählt jedes Werkstück für sich."""
    n = 0
    for s in stangen:
        fest = {t.get("werkstueck") for t in s.get("teile") or () if t.get("drehfreigabe") == opt.FEST}
        n += sum(1 for w in s["werkstuecke"] if w["nr"] in fest) if s.get("werkstuecke") else bool(fest)
    return n


def stangenwechsel_zeiten(m):
    """(Stangenwechsel, Stangenwechsel SN) der Maschine in s; SN leer (ältere Dateien, Snapshot) = normaler Wert."""
    wechsel = _n(m.get("stangenwechsel"))
    sn = m.get("stangenwechsel_sn")
    return wechsel, wechsel if sn is None else _n(sn)


def material_text(werkstoff, oberflaeche):
    """'1.4301' bzw. '1.4301 K240' für Listen und Papiere."""
    return f"{werkstoff} {oberflaeche}" if oberflaeche else str(werkstoff or "")


def kategorie(werkstoff_id, k):
    return (k.werkstoffe.get(werkstoff_id) or {}).get("kategorie")


def grenze_ueberschritten(m, profil, kgm, stange=None):
    """Prüfung gegen die Maschinengrenzen max./min. Hüllkreis-Ø, max. Metergewicht und max. Stangengewicht des
    Laders (leer = keine Grenze; min. Hüllkreis und Stangengewicht: Plan ArTube-Unterlagen C2, 12.11.2026).
    profil: Profilzeile (form, a, b), kgm: kg/m oder None, stange: Stangenlänge [mm] oder None.
    Ergebnis: Grund als Text oder None."""
    hk = huellkreis(profil) if profil else None
    if _n(m.get("max_huellkreis")) > 0 and hk is not None and hk > m["max_huellkreis"] + EPS:
        return "Hüllkreis größer als Maschine zulässt"
    if _n(m.get("min_huellkreis")) > 0 and hk is not None and hk < m["min_huellkreis"] - EPS:
        return "Profil kleiner als die Maschine spannen kann"
    if _n(m.get("max_kg_m")) > 0 and kgm is not None and kgm > m["max_kg_m"] + EPS:
        return "Metergewicht über Maschinengrenze"
    if _n(m.get("max_stange_kg")) > 0 and kgm is not None and _n(stange) > 0 and \
            kgm * _n(stange) / 1000 > m["max_stange_kg"] + EPS:
        return "Stange schwerer als der Lader zulässt"
    return None


def kg_je_m(profil_id, werkstoff_id, k):
    p, w = k.profile.get(profil_id), k.werkstoffe.get(werkstoff_id)
    if not p or not w:
        return None
    fl = flaeche_wirksam(p)
    if fl is None or w.get("dichte") is None:
        return None
    return fl * w["dichte"] / 1000


# ------------------------------------------------------------------ Positionswerte
def position_werte(p, kopf, k, tabellen):
    """Berechnete Spalten einer Position (im Merker je Position einmal, jeder Aufrufer bekommt ein eigenes dict)."""
    return dict(_gemerkt(("position_werte", id(p), id(kopf), id(k), id(tabellen)), (p, kopf, k, tabellen),
                         lambda: _position_werte_inhalt(p, kopf, k, tabellen)))


# C-2026-009 Phase 5 (Patrick 11.12.2026, B-08): über die Rechenläufe hinweg nach Inhalt gemerkt. Jede Staffelstufe,
# jedes Neuladen und der Maschinenvergleich rechneten dieselben Positionswerte neu (Angebot M: 4004 von 6100 Aufrufen
# mit schon gerechneten Eingaben). Schlüssel: die ganze Position, der Kopf ohne die Felder, die die Positionswerte nie
# lesen (Zugriffs-Spur, tests/test_berechnungssteuerung_1112.py), die Stammdaten-Objekte und der Tag.
KOPF_OHNE_POSITIONSWERTE = ("ergebnis", "geaendert", "stand", "optimiert_am", "optimiert_erstmals", "vk_am", "vk_netto",
                            "vk_gewinn", "vorgang", "freigabe", "bearbeiter", "id", "staffelpreise", "versand",
                            "preisbasis")
_PW_MERK = rechenmerker.Merker("Positionswerte (gleiche Eingaben)", 4000, gilt_s=600.0)


def _position_werte_inhalt(p, kopf, k, tabellen):
    if getattr(_MERKER, "werte", None) is None or type(p) is not dict or type(kopf) is not dict:
        return _position_werte(p, kopf, k, tabellen)
    try:
        kt = _gemerkt(("repr_kopf_positionswerte", id(kopf)), kopf,
                      lambda: repr({n: w for n, w in kopf.items() if n not in KOPF_OHNE_POSITIONSWERTE}))
        pt = repr(p)
    except Exception:           # noqa: BLE001 – ohne Darstellung: rechnen wie bisher
        return _position_werte(p, kopf, k, tabellen)
    if " at 0x" in pt or " at 0x" in kt:
        return _position_werte(p, kopf, k, tabellen)
    import datetime
    wert = _PW_MERK.holen((pt, kt, id(k), id(tabellen), datetime.date.today().toordinal()),
                          lambda: (k, tabellen, _position_werte(p, kopf, k, tabellen)))
    # ohne tiefe Kopie: die Werte enthalten ganze Stammdaten-Tabellen (Zusatzarbeiten, Gewinde, Einstellungen), die
    # wie bisher geteilt und nie verändert werden; position_werte gibt jedem Aufrufer ein eigenes dict
    return wert[2]


def _position_werte(p, kopf, k, tabellen):
    m = maschine(kopf, k) or {}
    pr = k.profile.get(p.get("profil_id")) if not _leer(p.get("profil_id")) else None
    w = {}
    w["profilform"] = pr.get("form") if pr else None
    w["querschnitt"] = flaeche_wirksam(pr) if pr else None
    w["huellkreis"] = huellkreis(pr) if pr else None
    w["profil_abm"] = (pr.get("form"), pr.get("a"), pr.get("b"), pr.get("wand")) if pr else None   # Packmaß (paletten)
    w["grundwerkstoff"] = kategorie(p.get("werkstoff_id"), k)     # Packkern 3.0: je Packstück nur einer
    w["wand"] = (_n(pr.get("wand")) if pr else None)
    w["wand_schneiden"] = wand_schneiden(pr) if pr else None     # größte Wandstärke: Schneiddaten
    kgm = kg_je_m(p.get("profil_id"), p.get("werkstoff_id"), k) if w["querschnitt"] is not None else None
    w["kg_m"] = kgm
    je = p.get("je_umfang") if isinstance(p.get("je_umfang"), (int, float)) and p["je_umfang"] > 1 else 1
    w["gewicht"] = kgm * p["laenge"] / 1000 / je if kgm is not None and not _leer(p.get("laenge")) else None
    w["abfall_kg"] = None
    if je == 1:          # virtuelles Bauteil: Gewicht aus dem Volumen (auch ohne Metergewicht), der Rest ist Abfall
        g = virtuell.gewicht(p, (k.werkstoffe.get(p.get("werkstoff_id")) or {}).get("dichte"))
        if g is not None:
            if w["gewicht"] is not None:
                w["abfall_kg"] = max(0.0, w["gewicht"] - g)
            w["gewicht"] = g
    # Material: Rohrstücke (Halbschalen: mehrere Teile aus einem Rohrumfang)
    w["laenge_gesamt"] = (p["laenge"] * rohrstuecke(p) if not _leer(p.get("laenge")) and not _leer(p.get("stueck"))
                          else None)
    w["gewicht_position"] = (w["gewicht"] * p["stueck"] if w["gewicht"] is not None and not _leer(p.get("stueck"))
                             else None)
    if _leer(p.get("profil_id")):
        w["stange"] = w["end"] = w["greif"] = w["nutz"] = None
    else:
        w["stange"] = stange_wirksam(p, kopf)
        w["end"] = pr["endbeschnitt"] if pr and pr.get("endbeschnitt") is not None else (m.get("endbeschnitt") or 0)
        w["greif"] = pr["greiferrest"] if pr and pr.get("greiferrest") is not None else (m.get("greiferrest") or 0)
        w["nutz"] = w["stange"] - w["end"] - w["greif"] if w["stange"] is not None else None
        w["nutz_lang"] = nutz_lang(p, kopf, k, tabellen, m, w) if w["stange"] is not None else None
        # Teil am Stangenende (Plan ArTube-Unterlagen A1): als letztes Teil so viel länger zulässig
        bonus = stangenende.bonus(m, w["greif"])
        w["nutz_ende"] = bonus if bonus > EPS and not stangenende.frei(
            p, m, w["greif"], p.get("b_gerade") != "nein", dreid.rest_letztes(p, m)) else 0.0
    if _leer(p.get("profil_id")) or _leer(p.get("werkstoff_id")):
        w["preis_hinterlegt"] = None
    else:
        werkstoff = k.werkstoffe.get(p["werkstoff_id"]) or {}
        w["preis_hinterlegt"] = (beigestellt(p) or _n(p.get("preis_m")) > 0 or preis_zeile(p["profil_id"], p["werkstoff_id"], k, tabellen)
                                 is not None or _n(werkstoff.get("tonnenpreis")) > 0)
    w["zusatzarbeiten"] = tabellen.get("zusatzarbeiten")
    w["gewinde_stamm"] = tabellen.get("gewinde")
    w["pruefregeln"] = tabellen.get("pruefregeln")
    w["einstellungen"] = tabellen.get("einstellungen")       # Kantbarkeit der Blech-Positionen (dfm.blech_position)
    w["vorschub"] = None
    w["gas"] = None
    if ist_baugruppe(p):         # Schweißbaugruppe: Daten für ihren Status (Kennwerte, Stundensätze des Angebots)
        w["bg_tabellen"] = {n: tabellen.get(n) or () for n in ("schweissverfahren", "schweiss_kennwerte",
                                                               "schweiss_faktoren", "schweiss_regeln")}
        w["saetze"] = zeitbasis(kopf, k, tabellen)["saetze"]
    if kein_laserteil(p):        # eingekauftes Teil, Baugruppe: nur Gewicht (Fracht), keine Fertigungswerte
        g = p.get("gewicht_teil")
        w["gewicht"] = g if isinstance(g, (int, float)) and g > 0 else None
        w["gewicht_position"] = (w["gewicht"] * p["stueck"] if w["gewicht"] is not None and not _leer(p.get("stueck"))
                                 else None)
        return w
    if w["wand_schneiden"] is not None and not _leer(p.get("werkstoff_id")) and not _leer(kopf.get("maschine")):
        sd = schneiddaten(kopf.get("maschine"), p["werkstoff_id"], w["wand_schneiden"], tabellen,
                          kategorie(p["werkstoff_id"], k), werkstoff_schneiden(p, k))
        w["vorschub"] = _n(sd.get("vorschub_gross")) if sd else None
        w["gas"] = sd.get("gas") if sd else None
        w["wand_zu_dick"] = None if sd else wand_ueber_schneiddaten(
            kopf.get("maschine"), p["werkstoff_id"], kategorie(p["werkstoff_id"], k), w["wand_schneiden"], tabellen)
        if not sd and oxidfrei(p) and not w["wand_zu_dick"]:
            w["wand_zu_dick"] = (f"keine N₂-Schneiddaten für {zahl(w['wand_schneiden'], 1)} mm (Kante oxidfrei) – "
                                 "Schneiddaten ergänzen oder oxidfrei abwählen")
        d3 = zeit_3d(p, kopf, w["wand_schneiden"], tabellen, k, (1, 1, 1, 1, 0)) if sd else None
        w["fehlt_3d"] = d3["fehlt"] if d3 else None
        ez = zeit_enden(p, kopf, sd, tabellen, k, w["vorschub"]) if sd else None
        w["fehlt_ende"] = ez["fehlt"] if ez else None
    return w


def wand_ueber_schneiddaten(maschinen_id, werkstoff_id, kat, wand, tabellen):
    """Text, wenn die Maschine Schneiddaten für Werkstoff bzw. Kategorie hat, aber alle nur für dünnere Wände: die
    Wand liegt dann über dem, was die Maschine schneidet (Plan Schneidtabellen 29.10.2026, V4), sonst None."""
    bis = [z["wand_bis"] for z in tabellen.get("schneiddaten") or () if z.get("maschinen_id") == maschinen_id
           and isinstance(z.get("wand_bis"), (int, float))
           and (z.get("werkstoff_id") == werkstoff_id if not _leer(z.get("werkstoff_id"))
                else not _leer(kat) and z.get("kategorie") == kat)]
    if not bis or wand <= max(bis):
        return None
    return (f"Wandstärke {zahl(wand, 1)} mm über den Schneiddaten von {maschinen_id} (bis {zahl(max(bis), 1)} mm) – "
            "Maschine prüfen oder Zeit von Hand eintragen")


def preis_zeile(profil_id, werkstoff_id, k, tabellen):
    """Gültige Zeile aus 'Preise' (Prüfung OK) für Profil + Werkstoff, sonst None."""
    from .stammdaten import PREISE, pruefen
    for z in tabellen["preise"]:
        if z.get("profil_id") == profil_id and z.get("werkstoff_id") == werkstoff_id and pruefen(PREISE, z, k) == "OK":
            return z
    return None


def schneiddaten(maschinen_id, werkstoff_id, wand, tabellen, kategorie=None, werkstoff=None):
    """Schneiddaten-Zeile wie _schneiddaten (im Merker je Eingabe einmal gesucht; die Zeile selbst ist dieselbe)."""
    return _gemerkt(("schneiddaten", maschinen_id, werkstoff_id, wand, id(tabellen), kategorie, id(werkstoff)),
                    (tabellen, werkstoff),
                    lambda: _schneiddaten(maschinen_id, werkstoff_id, wand, tabellen, kategorie, werkstoff))


def _schneiddaten(maschinen_id, werkstoff_id, wand, tabellen, kategorie=None, werkstoff=None):
    """Schneiddaten-Zeile für Maschine + Werkstoff und Wandstärke, sonst None.
    Zuerst die Zeilen des Werkstoffs, ohne passende die Zeilen seiner Kategorie (Werkstoff-ID leer). Je Schneidgas
    gilt die Zeile mit der kleinsten 'Wandstärke bis' ≥ wand; N₂ geht vor O₂, Zeilen ohne Gas zuletzt. So endet N₂
    dort, wo die N₂-Zeilen enden, darüber gilt O₂. werkstoff = Stammdatenzeile des Werkstoffs (24.10.2026):
    Schneidgas 'nur N₂'/'nur O₂' lässt nur dieses Gas (und Zeilen ohne Gas) zu, der Vorschub-Faktor gilt für die
    Zeilen der Kategorie (Patrick „2a“: nicht für eigene Zeilen des Werkstoffs)."""
    alle = [z for z in tabellen["schneiddaten"] if z.get("maschinen_id") == maschinen_id and z.get("wand_bis") is not None]
    eigene_alle = [z for z in alle if z.get("werkstoff_id") == werkstoff_id and not _leer(werkstoff_id)]
    kat_alle = [z for z in alle if _leer(z.get("werkstoff_id")) and not _leer(kategorie) and z.get("kategorie") == kategorie]
    eigene = [z for z in eigene_alle if z["wand_bis"] >= wand]
    kat = [z for z in kat_alle if z["wand_bis"] >= wand]
    gase = gase_von(werkstoff)
    if gase == GASE and (tabellen.get("einstellungen") or {}).get("druckluft") == "ja":
        gase = (LUFT,) + GASE                  # D3: Druckluft vor N₂, nur eingeschaltet
    for kandidaten, voll in ((eigene, eigene_alle), (kat, kat_alle)):
        for gas in gase + (None,):
            je_gas = [z for z in kandidaten if (z.get("gas") or None) == gas]
            if je_gas:
                z = min(je_gas, key=lambda z: z["wand_bis"])
                if interpolieren(tabellen):
                    z = _zwischen(z, [x for x in voll if (x.get("gas") or None) == gas], wand)
                if wand is not None and z["wand_bis"] > wand and not any(
                        x["wand_bis"] < wand for x in voll if (x.get("gas") or None) == gas):
                    z = dict(z, unter_gemessen=True)       # MACH-014: dünner als die kleinste Stufe
                f = vorschub_faktor(werkstoff)
                if kandidaten is kat and f != 1:
                    z = dict(z, **{n: round(z[n] * f) for n in VORSCHUB_FELDER if isinstance(z.get(n), (int, float))})
                return z
    return None


# Schneiddaten zwischen den Wandstufen (Prüfung Kalkulationsbasis 2, Patrick 02.11.2026 „Alle Empfehlungen“): eine
# Wand zwischen zwei Zeilen desselben Gases rechnet mit linear interpolierten Vorschüben, Einstech- und Eckzeit statt
# mit den Werten der nächstgrößeren Stufe (2,6 mm nicht mehr mit den 3-mm-Werten). Über die letzte Zeile hinaus nie.
# Festgeschriebene Angebote ohne Merker 'sd_interpolieren' rechnen wie verschickt mit der Stufe.
SD_INTERPOLIEREN = "ja"
INTERPOL_FELDER = ("vorschub_gross", "vorschub_mittel", "vorschub_klein", "vorschub_gravur", "einstechzeit", "zeit_ecke")


# Laserzeit vollständig berechnet (Plan 16.11.2026, Phasen 2 und 3): Radien/Ecken, kleine Konturen, Kopfhub, Stangen-
# wechsel und Nebenzeit aus der Dynamik. Festgeschriebene Angebote ohne Merker 'laserzeit_berechnet' rechnen wie
# verschickt (Ecke = Vorschub ÷ Beschleunigung bzw. feste Zeiten).
LASERZEIT_BERECHNET = "ja"


def laserzeit_berechnet(tabellen):
    """True: Radien, Konturen und Nebenzeiten berechnet (Vorgabe); False: festgeschriebenes Angebot von davor."""
    return (((tabellen or {}).get("einstellungen") or {}).get("laserzeit_berechnet", LASERZEIT_BERECHNET)
            == LASERZEIT_BERECHNET)


def radius_profil(pr):
    """Außenradius [mm] eines Quadrat-/Rechteckrohrs (Herstellerwert oder nach EN 10219), sonst 0 (scharfe Ecke)."""
    from .stammdaten import _radius_wirksam
    return _n(_radius_wirksam(pr)) if pr else 0.0


def interpolieren(tabellen):
    """True: Schneiddaten zwischen den Wandstufen interpolieren (Vorgabe); False: festgeschriebenes Angebot von davor."""
    return ((tabellen or {}).get("einstellungen") or {}).get("sd_interpolieren", SD_INTERPOLIEREN) == SD_INTERPOLIEREN


def _zwischen(z, je_gas, wand):
    """Zeile z (kleinste 'Wandstärke bis' ≥ wand) mit Werten zwischen der nächstkleineren Zeile desselben Gases und z;
    z unverändert, wenn die Wand genau auf der Stufe liegt oder keine kleinere Zeile da ist. 'interpoliert' =
    (Wand der unteren Zeile, Wand der oberen Zeile) für die Anzeige."""
    if wand is None or z["wand_bis"] <= wand:
        return z
    tiefer = [x for x in je_gas if x["wand_bis"] < wand]
    if not tiefer:
        return z
    u = max(tiefer, key=lambda x: x["wand_bis"])
    t = (wand - u["wand_bis"]) / (z["wand_bis"] - u["wand_bis"])
    out = dict(z, interpoliert=(u["wand_bis"], z["wand_bis"]))
    for n in INTERPOL_FELDER:
        a, b = u.get(n), z.get(n)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and a > 0 and b > 0:
            out[n] = a + t * (b - a)
    return out


# Herkunft und Sicherheit der Schneiddaten je Teil (MACH-014, Patrick 12.11.2026 „Alle Empfehlungen“): nur Anzeige,
# kein Wert wird erfunden. Sicherheit hoch = Zeile des Werkstoffs auf der Stufe mit Quelle Hersteller, eigene Messung
# oder Nachkalkulation; mittel = interpoliert, aus der Kategorie, Richtwert oder Quelle unbekannt; niedrig = dünner als die
# kleinste gemessene Wand oder Quelle geschätzt.
SD_SICHER = ("Hersteller", "eigene Messung", "Nachkalkulation")


def sd_herkunft(sd, wand=None):
    """dict(text, sicherheit, gruende) zur Schneiddaten-Zeile sd (aus schneiddaten()), None ohne Zeile."""
    if not sd:
        return None
    teile, gruende = [], []
    if _leer(sd.get("werkstoff_id")):
        teile.append(f"aus Kategorie {sd.get('kategorie') or ''}".strip())
        gruende.append("mittel")
    else:
        teile.append("Werkstoff")
    if sd.get("interpoliert"):
        u, o = sd["interpoliert"]
        teile.append(f"interpoliert {zahl(u, 1)}–{zahl(o, 1)} mm")
        gruende.append("mittel")
    elif sd.get("unter_gemessen"):
        teile.append(f"außerhalb der gemessenen Wand (Werte der Stufe {zahl(sd['wand_bis'], 1)} mm"
                     + (f" für {zahl(wand, 2)} mm)" if wand is not None else ")"))
        gruende.append("niedrig")
    elif wand is not None and sd.get("wand_bis") is not None and sd["wand_bis"] > wand + 1e-9:
        teile.append(f"Stufe bis {zahl(sd['wand_bis'], 1)} mm")
    q = sd.get("quelle") or ""
    teile.append(f"Quelle {q}" if q else "Quelle unbekannt")
    gruende.append("hoch" if q in SD_SICHER else "niedrig" if q == "geschätzt" else "mittel")
    if sd.get("datum"):
        teile.append(f"Stand {sd['datum']}")
    stufe = "niedrig" if "niedrig" in gruende else "mittel" if "mittel" in gruende else "hoch"
    return dict(text=", ".join(teile), sicherheit=stufe)


# ------------------------------------------------------------------ Werkstoff am Rohrlaser (Patrick 24.10.2026)
VORSCHUB_FELDER = ("vorschub_gross", "vorschub_mittel", "vorschub_klein", "vorschub_gravur")


def werkstoff_zeile(werkstoff_id, k):
    return (k.werkstoffe.get(werkstoff_id) if k is not None and not _leer(werkstoff_id) else None) or {}


# Oxidfreie Kante (Plan ArTube-Unterlagen D1, Patrick 12.11.2026): Positionsfeld 'oxidfrei' = ja schneidet mit N₂
OBERFLAECHE_OXIDFREI = ("pulver", "verzink", "lackier", "kataphores", "ktl")
_N2_ZEILEN = {}


def oxidfrei(p):
    return (p or {}).get("oxidfrei") == "ja"


def werkstoff_schneiden(p, k):
    """Werkstoffzeile für die Schneiddaten der Position: mit 'Kante oxidfrei (N₂)' = ja nur N₂ (eine Zeile je
    Werkstoffzeile, damit der Merker der Schneiddaten greift)."""
    w = werkstoff_zeile(p.get("werkstoff_id"), k)
    if not oxidfrei(p):
        return w
    alt = _N2_ZEILEN.get(id(w))
    if alt is None or alt[0] is not w:
        alt = (w, dict(w, gas_vorgabe="nur N₂"))
        _N2_ZEILEN[id(w)] = alt
    return alt[1]


def oxid_warnung(p, gas):
    """Text, wenn mit O₂ geschnitten wird und die Position danach pulverbeschichtet, lackiert oder verzinkt wird
    (Oxidschicht an der Kante haftet schlecht), sonst None."""
    if gas not in ("O₂", LUFT) or oxidfrei(p):
        return None
    namen = [z["name"] for z in zusatz_liste(p) if any(x in z["name"].lower() for x in OBERFLAECHE_OXIDFREI)]
    if not namen:
        return None
    return (f"{gas}-Schnitt vor {namen[0]}: Oxidschicht an der Kante – Spalte „Kante oxidfrei (N₂)“ = ja wählen oder "
            "Kante strahlen")


def gase_von(werkstoff):
    """Zulässige Schneidgase in der Reihenfolge der Suche: Vorgabe des Werkstoffs, sonst N₂ vor O₂."""
    v = (werkstoff or {}).get("gas_vorgabe")
    return (v.removeprefix("nur "),) if v in GAS_VORGABEN[1:] else GASE


def vorschub_faktor(werkstoff):
    """Vorschub-Faktor des Werkstoffs; leer oder ungültig = 1."""
    f = (werkstoff or {}).get("vorschub_faktor")
    return float(f) if isinstance(f, (int, float)) and not isinstance(f, bool) and 0 < f <= 3 else 1.0


def rohrart_angebot(kopf, profil_id, werkstoff_id):
    """Rohrart, die das Angebot für Profil + Werkstoff festlegt (angebote.rohrarten, Patrick 31.10.2026 Plan 6a), oder
    None (dann die Rohrart des Werkstoffs)."""
    r = ((kopf or {}).get("rohrarten") or {}).get(naht.gruppe_schluessel(profil_id, werkstoff_id))
    return r if r in ROHRARTEN else None


def rohrart(werkstoff_id, k, kopf=None, profil_id=None):
    """Wirksame Rohrart: die des Angebots für Profil + Werkstoff, sonst die des Werkstoffs; '' = nicht angegeben."""
    return rohrart_angebot(kopf, profil_id, werkstoff_id) or werkstoff_zeile(werkstoff_id, k).get("rohrart") or ""


def ohne_naht(werkstoff_id, k, kopf=None, profil_id=None):
    """Rohr ohne Schweißnaht (Rohrart nahtlos oder stranggepresst, aus dem Angebot oder dem Werkstoff): eine
    Nahtvorgabe der Teile entfällt, sie drehen frei und rechnen ohne Stangenwechsel SN (Patrick „4b“). „Naht innen
    geschabt“ hat eine Naht."""
    return rohrart(werkstoff_id, k, kopf, profil_id) in OHNE_NAHT


def naht_wirksam(p, k, kopf=None):
    """Nahtvorgabe der Position, wie sie gilt: bei Rohr ohne Naht 'keine Vorgabe'."""
    return naht.KEINE if ohne_naht(p.get("werkstoff_id"), k, kopf, p.get("profil_id")) else naht.vorgabe(p)


def laser_pruefen(p, m, k):
    """Text, wenn der Werkstoff nur mit Faserlaser geht und die Maschine ein CO₂-Laser ist, sonst None."""
    w = werkstoff_zeile(p.get("werkstoff_id"), k)
    if w.get("laser") == NUR_FASER and m and co2_maschine(m):
        return f"{p.get('werkstoff_id')} nur mit Faserlaser – Maschine {m.get('maschinen_id')} ist ein CO₂-Laser"
    return None


def laser_hinweise(positionen, k):
    """Laser-Hinweise der Werkstoffe im Angebot (Angebots-Check, Kalkulation, Werkstattpapiere):
    [dict(werkstoff, text, zeilen)] in der Reihenfolge der ersten Position, nur aktive Rohrlaser-Positionen."""
    out = {}
    for i, p in enumerate(positionen or ()):
        if not position_aktiv(p) or kein_laserteil(p):
            continue
        t = werkstoff_zeile(p.get("werkstoff_id"), k).get("laser_hinweis")
        if t:
            out.setdefault(p["werkstoff_id"], dict(werkstoff=p["werkstoff_id"], text=str(t), zeilen=[]))["zeilen"].append(i)
    return list(out.values())


# ------------------------------------------------------------------ Status
def saetze_von(p):
    """Anzahl Sätze einer Position: Stückzahl / Stück je Satz (None ohne Satz oder Stückzahl)."""
    if _leer(p.get("satz")) or _n(p.get("stueck")) <= 0:
        return None
    je = _n(p.get("je_satz"))
    return _n(p["stueck"]) / (je if je >= 1 else 1)


def satz_abweichung(p, positionen):
    """Text, wenn die Positionen des Satzes von p verschiedene Anzahlen Sätze ergeben (das Angebot rechnet den Satz
    mit der größten Anzahl, die Kalkulation mit den Stückzahlen), sonst None."""
    if not positionen or saetze_von(p) is None:
        return None
    satz = str(p.get("satz")).strip()
    n = _satz_anzahlen(positionen).get(satz, ())
    if len(n) < 2:
        return None
    return f"Satz {satz}: unterschiedliche Anzahl Sätze ({' / '.join(zahl(x, 2) for x in n)})"


def _satz_anzahlen(positionen):
    """{Satz: sortierte verschiedene Anzahlen Sätze} der aktiven Positionen (im Merker je Positionsliste einmal,
    vorher je Position die ganze Liste: quadratisch)."""
    def rechne():
        je = {}
        for q in positionen:
            if position_aktiv(q) and saetze_von(q) is not None:
                je.setdefault(str(q.get("satz")).strip(), set()).add(saetze_von(q))
        return {s_: sorted(v) for s_, v in je.items()}
    return _gemerkt(("satz_anzahlen", id(positionen)), positionen, rechne)


def wert_negativ(p):
    """Titel des ersten Zahlenfelds der Position, das nicht negativ sein darf, aber negativ ist (z. B. aus einer
    geänderten Datei), sonst None."""
    from .angebot import POSITIONEN
    for f in POSITIONEN.felder:
        if f.art in ("zahl", "ganz") and f.von == 0 and isinstance(p.get(f.name), (int, float)) and p[f.name] < 0:
            return f.titel
    return None


def grunddaten_fehler(p, profile, k):
    """Erste fehlende oder unbekannte Grundangabe einer Rohrlaser-Position (Profil, Werkstoff, Oberfläche,
    Teilelänge, Stückzahl) als Text ohne „FEHLER:“, sonst None. Gemeinsam für status() und gruppen_bilden()
    (Code-Audit D-1); profile = bekannte Profil-IDs."""
    if p.get("profil_id") not in profile:
        return "Profil unbekannt"
    if p.get("werkstoff_id") not in k.werkstoffe:
        return "Werkstoff unbekannt"
    ob = oberflaeche_von(p)
    if ob and ob not in k.oberflaechen:
        return "Oberfläche unbekannt"
    laenge = p.get("laenge")
    if not isinstance(laenge, (int, float)) or laenge <= 0:
        return "Teilelänge fehlt"
    stk = p.get("stueck")
    if not isinstance(stk, (int, float)) or stk < 1 or int(stk) != stk:
        return "Stückzahl fehlt"
    return None


def pruefungen(p, w=None, positionen=None, zusatz=None, gewinde=None):
    """Gemeinsame Einzelprüfungen einer Position (Code-Audit D-1), die status(), zukaufteil_status() und der
    Hinweis der Kalkulation jeweils in ihrer Reihenfolge abfragen: {Schlüssel: Text} nur der zutreffenden Punkte.
    Schlüssel: satz_vielfach, satz, zusatz, zusatz_zeit, gewinde, gewinde_preis, gewinde_bohrung (Gewinde passt nicht zur
    Bohrung, gewinde.widersprueche), kontur (nicht bei manueller Schneidzeit), bohrungen, anbau.
    zusatz/gewinde = Stammdaten; None = nicht prüfen."""
    erg = {}
    if not _leer(p.get("satz")) and _n(p.get("je_satz")) > 0 and _n(p.get("stueck")) % p["je_satz"] != 0:
        erg["satz_vielfach"] = "Stückzahl ist kein Vielfaches von Stück je Satz"
    abw = satz_abweichung(p, positionen)
    if abw:
        erg["satz"] = abw
    if not _leer(p.get("bg_knoten")):
        t = baugruppe.teil_pruefen(p, positionen)
        if t:
            erg["baugruppe"] = t
    if zusatz is not None:
        u = zusatz_unbekannt(p, zusatz)
        if u:
            erg["zusatz"] = u
        u = zusatz_ohne_zeit(p, zusatz)
        if u:
            erg["zusatz_zeit"] = u
    if gewinde is not None and not _leer(p.get("gewinde")):
        g = gewinde_unbekannt(p.get("gewinde"), gewinde)
        if g:
            erg["gewinde"] = g
        else:
            g = gewinde_ohne_preis(p.get("gewinde"), gewinde, gewinde_preise_position(p))
            if g:
                erg["gewinde_preis"] = g
            from .gewinde import widersprueche     # Gewindeerkennung G2 (18.12.2026): Gewinde passt nicht zur Bohrung
            g = widersprueche(p, gewinde)
            if g:
                erg["gewinde_bohrung"] = g[0] + (f" (+{len(g) - 1} weitere)" if len(g) > 1 else "")
    if w is not None and _leer(p.get("zeit_manuell")):
        kontur = konturen_pruefen(p, w.get("wand_schneiden"))
        if kontur:
            erg["kontur"] = kontur
    if bohrbild_offen(p):
        erg["bohrungen"] = "Bohrungen ungeprüft"
    if anbau_offen(p):
        erg["anbau"] = "Anbauteile ungeprüft"
    return erg


def zukaufteil_status(p, positionen=None, pruefregeln=None, einst=None, gewinde=None):
    """Status einer Zukaufteil-Position: Stückzahl, Zukaufartikel und Einkaufspreis (0 € zählt nicht); Blechteile
    aus dem Blech-Editor zusätzlich mit der Fertigungsprüfung (dfm.blech_position, Tabelle pruefregeln)."""
    if _leer(p.get("stueck")) or p["stueck"] < 1:
        return "FEHLER: Stückzahl fehlt"
    eintraege = zukauf.eintraege(p)
    if not eintraege:
        return "FEHLER: Zukaufartikel fehlt (Zukaufteile …)"
    for e in eintraege:
        if zukauf.ek_fehlt(dict(bezuege=[(e.get("stand") or {}).get("bezug") or {}])):
            return "WARNUNG: EK fehlt (Zukaufteil ohne Einkaufspreis)"
    befunde = dfm.blech_position(p, pruefregeln, einst)
    if befunde and befunde[0].stufe == dfm.FEHLER:
        return dfm.status(befunde)
    from . import blech
    gewinde = gewinde if blech.lesen(p.get("technik")) is not None else None     # Gewinde nur bei Blechen
    pr = pruefungen(p, positionen=positionen, gewinde=gewinde)
    for schluessel in ("satz_vielfach", "satz", "baugruppe"):
        if schluessel in pr:
            return "WARNUNG: " + pr[schluessel]
    if "gewinde" in pr:
        return f"WARNUNG: Gewinde '{pr['gewinde']}' nicht erkannt (Format 4xM6; 2xM8)"
    if "gewinde_preis" in pr:
        return f"WARNUNG: Gewinde {pr['gewinde_preis']} ohne Preis je Stück (Einstellungen › Gewinde)"
    if "gewinde_bohrung" in pr:
        return f"WARNUNG: Gewinde passt nicht zur Bohrung: {pr['gewinde_bohrung']} (Bohrungen prüfen)"
    if gewinde is not None and bohrbild_offen(p):
        return "WARNUNG: Gewinde-Vorschlag ungeprüft (Bohrungen prüfen)"
    return dfm.status(befunde) or "OK"


def status(p, w, kopf, k, eingeplant=None, positionen=None):
    """Status einer Position. eingeplant = Anzahl eingeplanter Teile laut Optimierung (oder None), positionen = alle
    Positionen des Angebots (Prüfung der Sätze)."""
    if ist_zukaufteil(p):
        return zukaufteil_status(p, positionen, *((w.get("pruefregeln"), w.get("einstellungen"), w.get("gewinde_stamm"))
                                                  if w else ()))
    if ist_baugruppe(p):
        return baugruppe.status(p, w, positionen)
    if all(_leer(p.get(f)) for f in ("profil_id", "werkstoff_id", "laenge", "stueck")):
        return ""
    m = maschine(kopf, k)
    ob = oberflaeche_von(p)
    fehler = grunddaten_fehler(p, k.profile, k)
    if fehler in ("Profil unbekannt", "Werkstoff unbekannt", "Oberfläche unbekannt"):
        return "FEHLER: " + fehler
    if w["querschnitt"] is None:
        return "FEHLER: Querschnitt fehlt (Profil)"
    if fehler:
        return "FEHLER: " + fehler
    negativ = wert_negativ(p)
    if negativ:
        return f"FEHLER: {negativ} darf nicht negativ sein"
    if m is None:       # mit dem Namen (MACH-006: Maschine der Position, nicht nur die des Kopfs)
        return f"FEHLER: Maschine {kopf['maschine']} unbekannt" if not _leer(kopf.get("maschine")) \
            else "FEHLER: Maschine fehlt/unbekannt"
    if m.get("max_stange") and w["stange"] is not None and w["stange"] > m["max_stange"]:
        return "FEHLER: Stange länger als Maschine zulässt"
    grenze = grenze_ueberschritten(m, k.profile.get(p.get("profil_id")), w["kg_m"], w.get("stange"))
    if grenze:
        return "FEHLER: " + grenze
    # passt das Teil nicht auf die Stange, aber auf eine vorgegebene oder längere Lieferlänge: kein FEHLER
    nutz = max(w["nutz"] + (w.get("nutz_ende") or 0), w.get("nutz_lang") or 0) if w["nutz"] is not None else None
    ganz = stangenende.ganze_stange(p, m, w["stange"], w.get("greif"), p.get("a_gerade") != "nein",
                                    p.get("b_gerade") != "nein") if w.get("stange") else None
    if (nutz is None or p["laenge"] + _n(m.get("schnittverlust")) > nutz) and ganz != "":
        return "FEHLER: Teil länger als Nutzlänge" + (f" (ganze Stange nicht möglich: {ganz})" if ganz else "")
    nahtlos = ohne_naht(p.get("werkstoff_id"), k, kopf, p.get("profil_id"))     # ohne Naht: Vorgabe entfällt (HINWEIS)
    naht_status = None if nahtlos else naht.pruefen(p, k.profile.get(p.get("profil_id")),
                                                    naht.stange_eingetragen(kopf, p.get("profil_id"), p.get("werkstoff_id")))
    if naht_status and naht_status.startswith("FEHLER"):
        return naht_status
    d3_status = dreid.pruefen(p, m, profil=k.profile.get(p.get("profil_id")))   # ohne 3D-Maschine: FEHLER
    if d3_status and d3_status.startswith("FEHLER"):
        return d3_status
    rest = dreid.rest_letztes(p, m)
    if rest > w["greif"] and p["laenge"] + _n(m.get("schnittverlust")) > nutz + w["greif"] - rest:
        return "FEHLER: Teil zu lang für das 3D-Greifmaß der Maschine"
    befunde = dfm.rohr(p, k.profile.get(p.get("profil_id")), m, w.get("pruefregeln"), w.get("wand"))
    stufe = {b.stufe for b in befunde}
    if dfm.FEHLER in stufe:
        return dfm.status(befunde)
    if eingeplant is not None and rohrstuecke(p) - eingeplant > 0:
        return "WARNUNG: nicht vollständig eingeplant"
    if w["preis_hinterlegt"] is False:
        return "WARNUNG: kein gültiger Materialpreis"
    kat_o = (k.oberflaechen.get(ob) or {}).get("kategorie") if ob else None
    if kat_o and kat_o != kategorie(p.get("werkstoff_id"), k):
        return f"WARNUNG: Oberfläche {ob} ist für {kat_o}"
    pr = pruefungen(p, w, positionen, w.get("zusatzarbeiten") or (), w.get("gewinde_stamm"))
    for schluessel in ("satz_vielfach", "satz", "baugruppe"):
        if schluessel in pr:
            return "WARNUNG: " + pr[schluessel]
    if "zusatz" in pr:
        return f"WARNUNG: Zusatzarbeit '{pr['zusatz']}' unbekannt"
    if "zusatz_zeit" in pr:
        return f"WARNUNG: {pr['zusatz_zeit']} ohne Zeit (Sekunden je Teil unter Zusatzarbeiten …)"
    if "gewinde" in pr:
        return f"WARNUNG: Gewinde '{pr['gewinde']}' nicht erkannt (Format 4xM6; 2xM8)"
    if "gewinde_preis" in pr:
        return f"WARNUNG: Gewinde {pr['gewinde_preis']} ohne Preis je Stück (Einstellungen › Gewinde)"
    if "gewinde_bohrung" in pr:
        return f"WARNUNG: Gewinde passt nicht zur Bohrung: {pr['gewinde_bohrung']} (Bohrungen prüfen)"
    laser = laser_pruefen(p, m, k)
    if laser:
        return "WARNUNG: " + laser
    if naht_status:
        return naht_status
    if d3_status and d3_status.startswith("WARNUNG"):
        return d3_status
    manuell = not _leer(p.get("zeit_manuell"))
    if "kontur" in pr:
        return "WARNUNG: " + pr["kontur"]
    if dfm.WARNUNG in stufe:
        return dfm.status(befunde)
    if not manuell and w.get("fehlt_3d"):
        return "WARNUNG: " + w["fehlt_3d"]
    sonder = sonderprofil_pruefen(p, k.profile.get(p.get("profil_id")), m)
    if sonder:
        return "WARNUNG: " + sonder
    if not manuell and w.get("fehlt_ende"):
        return "WARNUNG: " + w["fehlt_ende"]
    if not manuell and w.get("wand_zu_dick"):
        return "WARNUNG: " + w["wand_zu_dick"]
    from . import gravur_platzhalter
    gp = gravur_platzhalter.pruefen(p, kopf)
    if gp and gp[0].startswith("WARNUNG"):
        return gp[0]
    if _leer(p.get("schneidweg")) and not manuell:
        return "HINWEIS: Schneidweg fehlt"
    if w["vorschub"] is None and not manuell:
        return "HINWEIS: keine Schneiddaten"
    if nahtlos and naht.vorgabe(p) != naht.KEINE:
        ra = rohrart_angebot(kopf, p.get("profil_id"), p.get("werkstoff_id"))
        return f"HINWEIS: Rohr {ra} (im Angebot) – Nahtvorgabe entfällt" if ra else \
            f"HINWEIS: Werkstoff {p.get('werkstoff_id')} ohne Schweißnaht – Nahtvorgabe entfällt"
    if "bohrungen" in pr:
        return "HINWEIS: Bohrungen prüfen (Doppelklick)"
    if "anbau" in pr:
        return "HINWEIS: Anbauteile prüfen (Doppelklick)"
    if befunde:
        return dfm.status(befunde)
    if d3_status:
        return d3_status
    if manuell:
        return "HINWEIS: Schneidzeit manuell"
    # Meterpreis von Hand: keine Meldung, der berechnete Preis ist nur Vorgabe und wird in der Regel geändert
    # (Patrick 26.10.2026)
    if geometrie.nur_kalkuliert(p):
        return geometrie.STATUS
    if beigestellt(p):
        return "HINWEIS: Material vom Kunden beigestellt"
    oxid = oxid_warnung(p, w.get("gas"))      # D1: nur Hinweis (Plan „Hinweis O₂ + Pulver/Verzinken“)
    if oxid:
        return "HINWEIS: " + oxid
    hinweis = next((t for t in gravur_platzhalter.pruefen(p, kopf) if t.startswith("HINWEIS")), None)
    return hinweis or "OK"


# ------------------------------------------------------------------ Optimierung
def radius_angebot(kopf, profil_id, werkstoff_id):
    """Außenradius, den das Angebot für Profil + Werkstoff festlegt (angebote.radien), oder None (dann Stammdaten bzw.
    Vorgabe nach Norm). Gleiche Rohre im gleichen Werkstoff haben im Angebot immer denselben Radius."""
    r = ((kopf or {}).get("radien") or {}).get(naht.gruppe_schluessel(profil_id, werkstoff_id))
    return float(r) if isinstance(r, (int, float)) and not isinstance(r, bool) and r >= 0 else None


def aluminium(werkstoff_id, k):
    """Werkstoff der Kategorie Aluminium (Profile meist scharfkantig gepresst)."""
    return k is not None and kategorie(werkstoff_id, k) == "Aluminium"


def profil_im_angebot(profil, kopf, profil_id, werkstoff_id, k=None):
    """Profil (Stammdaten-Zeile) mit dem wirksamen Außenradius: Radius des Angebots, sonst der Stammdaten; ohne beides
    bei Aluminium 0 = scharfkantig (Patrick 24.10.2026), sonst leer = Vorgabe nach EN 10219."""
    if not profil or profil.get("form") not in opt.RADIUS_FORMEN:
        return profil
    r = radius_angebot(kopf, profil_id, werkstoff_id)
    if r is None:
        if not _leer(profil.get("r_aussen")) or not aluminium(werkstoff_id, k):
            return profil
        r = 0.0
    return dict(profil, r_aussen=r)


def rohrstuecke(p):
    """Rohrstücke einer Position: Stückzahl, bei mehreren Teilen aus einem Rohrumfang (Halbschalen, Feld je_umfang)
    Stückzahl ÷ je Umfang aufgerundet (Patrick 25.10.2026, „Rundrohr alle a“)."""
    stk = p.get("stueck")
    if not isinstance(stk, (int, float)) or stk < 1:
        return 0
    je = p.get("je_umfang")
    je = int(je) if isinstance(je, (int, float)) and je >= 1 else 1
    return -(-int(stk) // je)


def gruppen_bilden(kopf, positionen, k, tabellen=None, einst=None):
    """Optimierungsgruppen (Profil + Werkstoff + Oberfläche + Stangenlänge) aus den Positionen.
    Mit tabellen: ein Teil, das nicht auf die Stangenlänge des Angebots passt, aber auf eine längere Lieferlänge
    (ausweich_laengen), kommt trotzdem in die Gruppe; die Gruppe wird dann mit dieser Lieferlänge geplant.
    Ergebnis: (gruppen, fehler, neue_profile). Unbekannte Profile, deren ID dem Schema entspricht
    (z. B. 'RR 42,4x2,0'), werden aus dem Namen angelegt: sie stehen in neue_profile
    und zählen hier schon als vorhanden."""
    profile = {pid: dict(form=z.get("form"), a=_n(z.get("a")), b=z.get("b"), wand=z.get("wand"),
                         end=z.get("endbeschnitt"), greif=z.get("greiferrest"), flaeche=flaeche_wirksam(z),
                         r_aussen=z.get("r_aussen"))
               for pid, z in k.profile.items()}
    neue_profile = []
    for p in positionen:
        pid = p.get("profil_id")
        if not _leer(pid) and pid not in profile:
            d = opt.profil_aus_name(pid)
            if d is not None:
                profile[pid] = dict(form=d["form"], a=d["a"], b=d["b"], wand=d["wand"], end=None, greif=None,
                                    flaeche=d.get("flaeche_manuell") or flaeche_berechnet(dict(d, profil_id=pid)))
                neue_profile.append(dict(profil_id=str(pid), form=d["form"], a=d["a"], b=d["b"], wand=d["wand"],
                                         flaeche_manuell=d.get("flaeche_manuell"),
                                         bemerkung="automatisch aus Profil-ID angelegt"))
    m0 = maschine(kopf, k)
    if m0 is None:
        raise ValueError(f"Maschine '{kopf.get('maschine') or ''}' im Angebotskopf ist nicht in den Stammdaten.")

    def werte_maschine(m):
        return dict(end=_n(m.get("endbeschnitt")), greif=_n(m.get("greiferrest")), kerf=_n(m.get("schnittverlust")),
                    maxlen=m.get("max_stange"), abstand=_n(m.get("abstand")))
    me0 = werte_maschine(m0)
    std = kopf.get("stange") if isinstance(kopf.get("stange"), (int, float)) else None
    gruppen, fehler = {}, []
    from . import wenden
    # Universelle Konturverschachtelung (Patrick 25.11.2026): beliebige Endkonturen ineinander (Einstellung, Vorgabe ja)
    kontur_an = str((einst or {}).get("kontur_verschachtelung") or "ja").lower() != "nein"
    kontur_zugabe = _n(einstellung_wert(einst, "kontur_sicherheit")) if kontur_an else 0.0
    # Wenden im Nesting (Patrick 29.11.2026): das Nesting legt wendbare Teile mit Ende B vorn, wo es nach Auftrag 7.3
    # besser ist (Einstellung, Vorgabe ja); Gewichte = so viel Material muss es mindestens sparen
    wenden_an = str((einst or {}).get("nesting_wenden") or "ja").lower() != "nein"
    wenden_gewichte = (_n(einstellung_wert(einst, "nesting_wenden_strafe")),
                       _n(einstellung_wert(einst, "nesting_wenden_komplex")))
    for i, p in enumerate(positionen):
        r = ZEILE0 + i
        p = wenden.ansicht(p)       # Teil wenden (G8): gewendetes Duplikat mit getauschten Enden
        # Maschine je Position (MACH-006): Grenzen, Endbeschnitt, Greiferrest und Schnittverlust dieser Maschine,
        # eigene Gruppen (nie mit Teilen einer anderen Maschine auf einer Stange)
        mab = maschine_abweichend(p, kopf)
        m = k.maschinen.get(mab) if mab else m0
        me = werte_maschine(m) if mab and m else me0
        pid, wst, laenge, stk = p.get("profil_id"), p.get("werkstoff_id"), p.get("laenge"), p.get("stueck")
        laenge = laenge if isinstance(laenge, (int, float)) else None
        # Alternativpositionen (C-2026-007) liegen nie auf den Stangen des Angebots, Index bleibt erhalten
        if kein_laserteil(p) or ist_alternative(p) or all(_leer(v) for v in (pid, wst, laenge, stk)):
            continue
        name = p.get("artikel") or f"Zeile {i + 1}"
        stk_n = int(stk) if isinstance(stk, (int, float)) and stk >= 1 and int(stk) == stk else 0

        def fehl(grund):
            fehler.append(dict(index=i, pos=p.get("pos"), artikel=name, anzahl=stk_n, grund=grund))
        grund = grunddaten_fehler(p, profile, k)
        if grund:
            fehl("Stückzahl fehlt oder ungültig" if grund == "Stückzahl fehlt" else grund); continue
        if m is None:
            fehl(f"Maschine {mab} der Position ist nicht in den Stammdaten"); continue
        ob = oberflaeche_von(p)
        stange = p.get("stange") or std
        if not stange:
            fehl("Stangenlänge fehlt"); continue
        bs = "Kunde" if beigestellt(p) else ""
        mu = ist_muster(p)
        # Stangen von Hand vorgegeben: die längste vorgegebene Stange begrenzt die Teilelänge
        vorrat = stangen_vorgabe(kopf, _mit_maschine((pid, wst, ob, stange) + ((bs,) if bs else ())
                                                     + ((MUSTER,) if mu else ()), mab), me["maxlen"])
        if me["maxlen"] and stange > me["maxlen"] and not vorrat:
            fehl("Stange länger als Maschine zulässt"); continue
        lang = vorrat[0][0] if vorrat else stange
        pr = profile[pid]
        dichte = (k.werkstoffe.get(wst) or {}).get("dichte")
        grenze = grenze_ueberschritten(m, pr, pr["flaeche"] * dichte / 1000
                                       if pr["flaeche"] is not None and dichte is not None else None, stange)
        if grenze:
            fehl(grenze); continue
        end = pr["end"] if pr["end"] is not None else me["end"]
        greif = pr["greif"] if pr["greif"] is not None else me["greif"]
        rest = dreid.rest_letztes(p, m)          # 3D-Greifmaß, wenn das Teil das letzte der Stange ist
        b_ger = p.get("b_gerade") != "nein"
        # Teil am Stangenende (Plan ArTube-Unterlagen A1): als letztes Teil darf es in den Greiferrest
        bonus = stangenende.bonus(m, greif)
        ende_frei = bonus > EPS and not stangenende.frei(p, m, greif, b_ger, rest)
        greif_min = greif - bonus if ende_frei else greif
        # Ganze Stange ohne Trennschnitt (Plan ArTube-Unterlagen A3): eigene Gruppe ohne Anschnitt, Greiferrest und
        # Schnittverlust, je Stange ein Teil; die Enden bleiben roh (Einsparung beider Endschnitte im Schnittplan)
        if not vorrat and stangenende.ganze_stange(p, m, lang, greif, p.get("a_gerade") != "nein", b_ger) == "":
            key = (pid, wst, ob, stange, "ganz") + ((bs,) if bs else ()) + ((MUSTER,) if mu else ()) + \
                ((("Maschine", mab),) if mab else ())
            g = gruppen.setdefault(key, opt.Gruppe(pid, wst, stange, 0.0, 0.0, 0.0, 0.0, ob, beistellung=bs,
                                                   muster=mu, maschine=mab or ""))
            u = opt.schnittlaenge(pr["form"], pr["a"], pr["b"], pr["wand"], pr["flaeche"], pid,
                                  profil_im_angebot(pr, kopf, pid, wst, k).get("r_aussen"), pr.get("wand_max"))
            u = min(u, p["schneidweg"] / 2) if p.get("schneidweg") else u
            for n in range(1, (rohrstuecke(p) if stk_n else 0) + 1):
                g.teile.append(opt.Teil(r, p.get("pos"), name, n, min(laenge, lang), True, True,
                                        p.get("a_schnitt") or u, p.get("b_schnitt") or u, ganz=True))
            continue
        if end + laenge + me["kerf"] > lang - max(greif_min, rest) + EPS and not vorrat and not bs and not mu and tabellen and any(
                end + laenge + me["kerf"] <= lb - max(greif, rest) + EPS
                for _, lb in ausweich_laengen(pid, wst, stange, k, tabellen, m, einst)):
            pass                                 # passt auf eine längere Lieferlänge (Patrick 28.10.2026)
        elif end + laenge + me["kerf"] > lang - greif_min + EPS:
            fehl("Teil länger als Nutzlänge der Stange"); continue
        elif end + laenge + me["kerf"] > lang - max(greif, rest) + EPS:
            fehl("Teil zu lang für das 3D-Greifmaß der Maschine"); continue
        key = (pid, wst, ob, stange) + ((bs,) if bs else ()) + ((MUSTER,) if mu else ()) + \
            ((("Maschine", mab),) if mab else ())
        g = gruppen.setdefault(key, opt.Gruppe(pid, wst, stange, end, greif, me["kerf"], me["abstand"], ob,
                                               beistellung=bs, muster=mu, querschnitt=querschnitt_gehrung(pr),
                                               maschine=mab or ""))
        a_ger = p.get("a_gerade") != "nein"
        if ende_frei:
            g.ende_bonus = max(g.ende_bonus, bonus)
        u = opt.schnittlaenge(pr["form"], pr["a"], pr["b"], pr["wand"], pr["flaeche"], pid,
                              profil_im_angebot(pr, kopf, pid, wst, k).get("r_aussen"), pr.get("wand_max"))
        h = p.get("schneidweg")
        if h:
            u = min(u, h / 2)
        a_s = p.get("a_schnitt") or u
        b_s = p.get("b_schnitt") or u
        geh = dict(a_gehrung=None if a_ger else naht.ende_lesen(p.get("a_ende")),
                   b_gehrung=None if b_ger else naht.ende_lesen(p.get("b_ende")),
                   drehung={naht.FEST: opt.FEST, naht.UNBEKANNT: opt.UNBEKANNT}.get(naht_wirksam(p, k, kopf), opt.FREI))
        if geh["drehung"] == opt.FEST:
            # Kasten: Mitte der Seite wie Spalte und Prüfung (ein Winkel wie 50° aus einem Rundrohr, für mehrere
            # Positionen gesetzt, zählte sonst gerundet zur anderen Seite)
            geh["naht"] = naht.wirksamer_winkel(pr, p.get("naht_winkel"))
            if geh["naht"] is not None and p.get("_gewendet"):
                geh["naht"] = wenden.spiegeln(geh["naht"])
            if geh["naht"] is None:
                geh["drehung"] = opt.UNBEKANNT      # Winkel fehlt (FEHLER) oder Naht auf der Ecke: nicht drehen
        if geh["drehung"] == opt.FREI and not (a_ger and b_ger):
            # Gehrung ohne Richtung (Schneidweg-Rechner): frei drehbare Teile legen sich mit Drehung in jeder Lage
            # gleich gut ineinander, also mit angenommener Richtung planen (Patrick 22.10.2026)
            from .schneidweg import gehrung_ohne_richtung
            for seite, ger in (("a", a_ger), ("b", b_ger)):
                if not ger and geh[seite + "_gehrung"] is None:
                    ann = gehrung_ohne_richtung(p.get("technik"), {"a": "b", "b": "a"}[seite] if p.get("_gewendet")
                                                else seite, pr)
                    if ann:
                        geh[seite + "_gehrung"], geh["angenommen"] = ann, True
        if kontur_an and not (a_ger and b_ger):
            # Universelle Endkonturen (endkontur.py): Verlauf je Ende für das Verschachteln beliebiger Konturen
            ka, kb, gk = kontur_enden(p, profil_im_angebot(pr, kopf, pid, wst, k), a_ger, b_ger)
            if gk and (ka or kb):
                g.kontur_geo, g.kontur_zugabe = gk, kontur_zugabe
                geh.update(a_kontur=ka, b_kontur=kb)
        geh.update(a_komplex=wenden.komplex(p, "a"), b_komplex=wenden.komplex(p, "b"))
        if wenden_an and not wenden.automatisch(p):
            # die andere Lage: Rest hinter dem Teil (3D-Greifmaß) und Teil am Stangenende wie beim gewendeten Duplikat
            q = wenden.ansicht(dict(p, gewendet=wenden.JA))
            w_rest = dreid.rest_letztes(q, m)
            w_frei = bonus > EPS and not stangenende.frei(q, m, greif, q.get("b_gerade") != "nein", w_rest)
            if w_frei:
                g.ende_bonus = max(g.ende_bonus, bonus)
            geh.update(wendbar=True, w_rest=w_rest, w_ende_frei=w_frei)
            g.wenden, (g.wenden_strafe, g.komplex_strafe) = True, wenden_gewichte
        for n in range(1, (rohrstuecke(p) if stk_n else 0) + 1):     # Halbschalen: je Umfang aus einem Rohrstück
            g.teile.append(opt.Teil(r, p.get("pos"), name, n, laenge, a_ger, b_ger, a_s, b_s, rest=rest,
                                    ende_frei=ende_frei, **geh))
    if kontur_an:
        _konturen_nur_wo_noetig(gruppen.values())
    return list(gruppen.values()), fehler, neue_profile


def _konturen_nur_wo_noetig(gruppen):
    """Gruppen, in denen außer ebenen Gehrungen keine Endkontur vorkommt, rechnen wie bisher (ebene Gehrungen mit
    der bewährten Formel, gleiche Ergebnisse): dort fallen die Verläufe wieder weg."""
    for g in gruppen:
        if not g.kontur_geo:
            continue
        noetig = any((t.a_kontur and t.a_gehrung is None) or (t.b_kontur and t.b_gehrung is None) for t in g.teile)
        if not noetig:
            g.kontur_geo, g.kontur_zugabe = "", 0.0
            g.teile[:] = [dataclasses.replace(t, a_kontur=None, b_kontur=None) if (t.a_kontur or t.b_kontur) else t
                          for t in g.teile]


_KONTUR_ENDEN = {}


def kontur_enden(p, profil, a_gerade, b_gerade):
    """(Schlüssel Verlauf Ende A, Ende B, Schlüssel Geometrie) einer Position für das Verschachteln beliebiger
    Endkonturen (endkontur.py). Gewendetes Duplikat (wenden.ansicht): Enden getauscht und gespiegelt. Gerade Enden
    und Enden ohne beschreibbaren Verlauf (Nasen einer Steckverbindung) = None; offene Profile: alles None."""
    from . import endkontur, skizze as sk, schneidweg as sw
    if not profil:
        return None, None, ""
    gewendet = bool(p.get("_gewendet"))
    schl = (p.get("technik") or "", p.get("a_ende"), p.get("b_ende"), p.get("a_schnitt"), p.get("b_schnitt"),
            p.get("a_gerade"), p.get("b_gerade"), gewendet, repr(sorted(profil.items(), key=lambda x: x[0])))
    if schl in _KONTUR_ENDEN:
        return _KONTUR_ENDEN[schl]
    out = (None, None, "")
    try:
        qs = sk.Querschnitt(sw.mit_radius(profil, sw.lesen(p.get("technik"))))
        gk = endkontur.geo_schluessel(qs)
        if gk:
            # aus_position braucht die Felder der ungewendeten Position (Enden der Messung je Ende)
            roh = dict(p)
            if gewendet:
                for a, b in wenden_felder():
                    roh[a], roh[b] = p.get(b), p.get(a)
                roh["a_ende"], roh["b_ende"] = p.get("b_ende"), p.get("a_ende")
            e = sw.aus_position(sw.lesen(p.get("technik")), roh, profil)[0]
            quelle = {"a": e.get("b"), "b": e.get("a")} if gewendet else {"a": e.get("a"), "b": e.get("b")}
            keys = {}
            for seite, gerade in (("a", a_gerade), ("b", b_gerade)):
                keys[seite] = None if gerade else endkontur.profil_schluessel(
                    endkontur.ende_verlauf_zellen(qs, gk, quelle[seite] or {}, gewendet, d3=e.get("d3") is True))
            out = (keys["a"], keys["b"], gk)
    except (ValueError, TypeError, ZeroDivisionError, KeyError, AttributeError):
        out = (None, None, "")
    if len(_KONTUR_ENDEN) > 4000:
        _KONTUR_ENDEN.clear()
    _KONTUR_ENDEN[schl] = out
    return out


def wenden_felder():
    from . import wenden
    return wenden.FELDER_TAUSCH[:2]


def gruppe_schluessel(g):
    """Stangengruppe (wie gruppe_von) einer Optimierungsgruppe."""
    return _mit_maschine((g.profil, g.werkstoff, g.oberflaeche or "", g.stange)
                         + ((g.beistellung,) if g.beistellung else ()) + ((MUSTER,) if g.muster else ()),
                         g.maschine or None)


def stangen_vorgabe(kopf, gr, maxlen=None):
    """Von Hand vorgegebene Stangen der Gruppe gr (Patrick 26.10.2026): [(Länge, Anzahl)], längste zuerst, aus
    kopf['stangen_vorgabe'] {laengen_schluessel: [[Länge, Anzahl], …]}; Längen über maxlen (max. Stangenlänge der
    Maschine) fallen weg. [] = keine Vorgabe, die Gruppe plant mit beliebig vielen Stangen ihrer Länge."""
    v = (kopf.get("stangen_vorgabe") or {}).get(laengen_schluessel(gr))
    return [(laenge, n) for laenge, n in opt.vorrat_lesen(v) if not maxlen or laenge <= _n(maxlen) + EPS]


def ausweich_laengen(profil_id, werkstoff_id, stange, k, tabellen, m, einst=None):
    """Längere Lieferlängen, auf die die Optimierung ausweicht, wenn ein Teil nicht auf die Stangenlänge des Angebots
    passt (Patrick 28.10.2026: kein FEHLER, wenn das Teil z. B. auf die gewählte 12-m-Stange passt): Zeilen der
    Lieferlängen (ohne eigene Zeile ab Hüllkreis-Ø automatisch 12 m), unabhängig von der Einstellung
    'Lieferlängen vergleichen'; nicht bei Profilen mit 'Lieferlängen vergleichen = nein'. Ergebnis [(Lieferlänge,
    größte ladbare Stange)]: über der max. Stangenlänge der Maschine schneidet der Lieferant zu, das Werkstück ist dann
    höchstens max. Stangenlänge − Zuschnitt-Puffer lang."""
    if not tabellen or ((k.profile.get(profil_id) or {}).get("laengenvergleich") or "").strip().lower() == "nein":
        return []
    einst = einst if einst is not None else tabellen.get("einstellungen")
    maxw = _n((m or {}).get("max_stange"))
    puffer = math.ceil(_n(einstellung_wert(einst, "zuschnitt_puffer")) - EPS)
    out = []
    for z in lieferlaengen(profil_id, werkstoff_id, k, tabellen, einst):
        lz = z["laenge"]
        if stange is not None and lz <= _n(stange) + EPS:
            continue
        out.append((lz, maxw - puffer if maxw and lz > maxw + EPS else lz))
    return out


def basis_zu_kurz(g, m):
    """True, wenn ein Teil der Gruppe nicht auf die Stangenlänge des Angebots passt (nur über ausweich_laengen in
    der Gruppe)."""
    return variante_gruppe(g, g.stange, None) is None


def laengen_info(g, k, tabellen, m, einst=None):
    """laengen_der_gruppe; passt ein Teil nicht auf die Stangenlänge des Angebots (basis_zu_kurz), gilt diese als
    nicht ausführbar und die längeren Lieferlängen (ausweich_laengen) sind die Alternativen."""
    if not basis_zu_kurz(g, m):
        return laengen_der_gruppe(g, k, tabellen, einst)
    zeilen = lieferlaengen(g.profil, g.werkstoff, k, tabellen, einst)
    return dict(ausgenommen=False, zeilen=zeilen, basis_lieferbar=False, zu_kurz=True,
                basis_bestellbar=laengen_der_gruppe(g, k, tabellen, einst)["basis_lieferbar"],
                alternativen=sorted(lz for lz, _ in ausweich_laengen(g.profil, g.werkstoff, g.stange, k, tabellen, m,
                                                                     einst)))


def vorrat_text(vorrat):
    """'3 × 6.000 + 2 × 4.500 mm'"""
    return " + ".join(f"{n} × {mm_text(laenge)}" for laenge, n in vorrat) + " mm" if vorrat else ""


def querschnitt_gehrung(pr):
    """Querschnitt für das Ineinanderlegen von Gehrungen (optimierung.Gruppe.querschnitt): Rechteck- und
    Quadratrohr als Kasten mit der Breitseite oben, Rundrohr als Kreis, andere Profile () = nicht ineinanderlegen."""
    form = naht.form_von(pr)
    if form == "Rundrohr":
        return ("Rund", pr["a"] / 2)
    if form in ("Quadratrohr", "Rechteckrohr"):
        return ("Kasten",) + naht.seitenmasse(pr)
    return ()


def teil_kennung(t):
    """Werte eines Teils für die Prüfsumme. Teile ohne Gehrung, ohne Nahtvorgabe und mit zwei gleichen Enden wie vor
    0.6.23 (ältere Angebote bleiben aktuell); ein schräges und ein gerades Ende zählt mit, weil seit 0.6.23 nie mehr
    gewendet wird."""
    alt = (t.zeile, t.pos, t.artikel, t.nr, t.laenge, t.a_gerade, t.b_gerade, t.a_schnitt, t.b_schnitt)
    neu = (t.a_gehrung, t.b_gehrung, t.drehung, t.naht)
    d3 = (("3D-Greifmaß", t.rest),) if t.rest else ()       # ohne 3D wie bisher (Angebote bleiben aktuell)
    if t.ende_frei:                                          # Teil am Stangenende (A1); sonst wie bisher
        d3 += ("Stangenende",)
    if t.a_kontur or t.b_kontur:                             # Endkonturen verschachtelt (endkontur.py); sonst wie bisher
        d3 += (("Endkontur", t.a_kontur, t.b_kontur),)
    if neu == (None, None, opt.FREI, None) and t.a_gerade == t.b_gerade:
        return alt + d3
    return alt + neu + ("nie wenden",) + d3


def laengen_eingaben(gruppen, kopf, k, tabellen, einst):
    """Was der Vergleich der Lieferlängen verwendet (für die Prüfsumme); leer ohne Lieferlängen."""
    daten = []
    m = maschine(kopf, k) or {}
    for g in gruppen:
        info = laengen_info(g, k, tabellen, m, einst)
        if info["zeilen"] or info["ausgenommen"]:
            daten.append([g.profil, g.werkstoff, g.oberflaeche, g.stange, info["ausgenommen"], info["basis_lieferbar"],
                          [[z.get(n) for n in ("laenge", "basis", "preis")] for z in info["zeilen"]]])
    if not daten and not kopf.get("laengenwahl"):
        return []
    return [daten, m.get("max_stange"), einstellung_wert(einst, "zuschnitt_verlust"), kopf.get("laengenwahl") or {},
            m.get("min_stange"), einstellung_wert(einst, "zuschnitt_puffer")]


MEHRVERSCHNITT_VORGABE = 0.0       # Plan PROfirst H1 (12.11.2026): Vorgabe aus, eingeschaltet empfohlen 2 %


# C-2026-009 Phase 1 (Patrick 11.12.2026): Angebots-, Werkstatt- und Kalkulations-PDF fragten den Stand der Optimierung
# bis zu 20-mal je Klick ab, jedes Mal mit allen Gruppen neu gebildet. Gleiche Eingaben (Inhalt), dieselben
# Stammdaten-Objekte mit demselben Inhalt der gelesenen Stammdaten wie beim Kalkulations-Merker: dieselbe Kennung.
_KENNUNG_MERK = rechenmerker.Merker("Optimierungs-Kennung (gleiche Eingaben)", 32, gilt_s=600.0)


def eingabe_kennung(kopf, positionen, k, tabellen=None, einst=None):
    """Prüfsumme über alles, was die Optimierung verwendet. Weicht sie von der gespeicherten ab,
    ist die Optimierung veraltet."""
    try:
        text = repr((kopf, positionen, einst))
        stamm = _stamm_gelesen(k, tabellen, positionen)
    except Exception:           # noqa: BLE001 – ohne Darstellung: rechnen wie bisher
        text = stamm = None
    if text is None or stamm is None or " at 0x" in text:
        return _eingabe_kennung(kopf, positionen, k, tabellen, einst)
    import datetime
    return _KENNUNG_MERK.holen((text, stamm, id(k), id(tabellen), datetime.date.today().toordinal()),
                               lambda: (k, tabellen, _eingabe_kennung(kopf, positionen, k, tabellen, einst)))[2]


def _stamm_gelesen(k, tabellen, positionen):
    """Inhalt der Stammdaten, die Kalkulation und Optimierung aus dem Kontext lesen, und Größe jeder Tabelle (falls
    jemand sie im selben Objekt ändert; sonst gilt die id der Objekte)."""
    return repr((getattr(k, "maschinen", None), getattr(k, "stundensaetze", None), getattr(k, "oberflaechen", None),
                 [(getattr(k, "profile", {}).get(p.get("profil_id")), getattr(k, "werkstoffe", {}).get(p.get("werkstoff_id")))
                  for p in positionen if p],
                 sorted((n, id(w), len(w) if hasattr(w, "__len__") else w) for n, w in (tabellen or {}).items())))


def _eingabe_kennung(kopf, positionen, k, tabellen=None, einst=None):
    try:
        gruppen, fehler, neue = gruppen_bilden(kopf, positionen, k, tabellen, einst)
    except ValueError as e:
        return "fehler:" + str(e)
    # Oberfläche nur, wenn gesetzt: ältere Angebote ohne Oberfläche bleiben aktuell
    daten = [[(g.profil, g.werkstoff, g.stange, g.endbeschnitt, g.greiferrest, g.kerf, g.abstand,
               [teil_kennung(t) for t in g.teile]) + ((g.oberflaeche,) if g.oberflaeche else ())
              + (("Stangenende", g.ende_bonus),) * (g.ende_bonus > EPS)
              + ((g.beistellung,) if g.beistellung else ()) + ((MUSTER,) if g.muster else ())
              # Endkonturen verschachtelt: Sicherheitsabstand gehört dazu (sonst gilt ein zu enger Plan als aktuell)
              + ((("Endkontur", g.kontur_geo, g.kontur_zugabe),) if g.kontur_geo else ())
              for g in gruppen],
             [sorted(f.items()) for f in fehler], [sorted(n.items()) for n in neue]]
    laengen = laengen_eingaben(gruppen, kopf, k, tabellen, einst)
    if laengen:                  # nur mit Lieferlängen: ältere Angebote bleiben aktuell
        daten.append(laengen)
    maxlen = (maschine(kopf, k) or {}).get("max_stange")
    vorgaben = [[laengen_schluessel(gruppe_schluessel(g)), stangen_vorgabe(kopf, gruppe_schluessel(g), maxlen)]
                for g in gruppen]
    arm = einstellung_wert((tabellen or {}).get("einstellungen"), "muster_mehrverschnitt")
    if arm and arm != MEHRVERSCHNITT_VORGABE:     # nur eingeschaltet: ältere Angebote bleiben aktuell
        daten.append(["Mehrverschnitt Belegungen", arm])
    if any(v for _, v in vorgaben):      # nur mit vorgegebenen Stangen: ältere Angebote bleiben aktuell
        daten.append(["Stangen vorgegeben", [x for x in vorgaben if x[1]]])
    return hashlib.sha1(json.dumps(daten, default=str, sort_keys=True).encode()).hexdigest()


def wenden_vergleich(g, folgen):
    """Wenden im Nesting (Patrick 29.11.2026): (Text für die Bewertung, Anzahl gewendeter Teile). Verglichen wird mit
    derselben Gruppe ohne Wenden (nur wenn ein Teil gewendet ist; das Ergebnis merkt sich optimierung)."""
    n = sum(1 for f in folgen for t, _ in f if t.gewendet)
    if not n:
        return "", 0
    ohne = opt.optimiere(dataclasses.replace(g, wenden=False, bewiesen=False, schranke=0))
    d_st = len(ohne) - len(folgen)
    d_mm = sum(opt.verbrauch(g, f) for f in ohne) - sum(opt.verbrauch(g, f) for f in folgen)
    teile = f"{n} Teil{'e' if n > 1 else ''} gewendet (Ende B vorn)"
    if d_st > 0:
        return f"; Wenden spart {d_st} Stange{'n' if d_st > 1 else ''}, {teile}", n
    if d_mm > EPS:
        return f"; Wenden spart {mm_text(d_mm)} mm, {teile}", n
    k_ohne = sum(1 for f in ohne for t, _ in f if t.b_komplex)
    k_mit = sum(1 for f in folgen for t, _ in f if t.b_komplex)
    if k_mit < k_ohne:
        return f"; {teile}, {k_ohne - k_mit} komplexe Abschnittsschnitte vermieden", n
    return f"; {teile}", n


def drehung_text(ohne, stangen, gespart):
    """Zusatz zur Bewertung einer Gruppe: Ersparnis durch Drehen und Ineinanderlegen der Gehrungen."""
    if ohne is None:
        return f"; Gehrungen ineinander: {mm_text(gespart)} mm gespart" if gespart > EPS else ""
    if ohne > stangen:
        n = ohne - stangen
        return f"; Drehen spart {n} Stange{'n' if n > 1 else ''}, Gehrungen ineinander {mm_text(gespart)} mm"
    if gespart > EPS:
        return f"; Gehrungen ineinander {mm_text(gespart)} mm, Drehen spart keine Stange"
    return "; Drehen bringt keine Verbesserung"


def naht_text(t):
    """Nahtvorgabe eines Teils für Schnittplan und Werkstattpapiere ('' = frei drehbar)."""
    if t.drehung == opt.UNBEKANNT:
        return "Naht unbekannt, nicht drehen"
    if t.drehung == opt.FEST:
        return f"Naht {t.naht:g}° fest".replace(".", ",") if t.naht is not None else "Naht fest"
    return ""


def teil_zeichen(t):
    """Markierung eines Teils im Stangenbild und in den Werkstattpapieren: (Lage der Naht auf der Stange [°] oder
    None, Kurztext). Lage wie die Naht: Blick von Ende A, 0° oben, 90° rechts (Rechteckrohr mit der Breitseite oben).
    Kurztext leer = frei drehbar und nicht gedreht, nichts anzeigen."""
    dreh = t.get("drehung") or 0
    if t.get("drehfreigabe") == opt.UNBEKANNT:
        return None, "Naht unbekannt, nicht drehen"
    lage, text = None, []
    if t.get("drehfreigabe") == opt.FEST:
        if t.get("naht") is not None:
            lage = (t["naht"] + dreh) % 360
            text.append(f"Naht {lage:g}°".replace(".", ","))
        else:
            text.append("Naht fest")
    if dreh:
        text.append(f"gedreht {dreh:g}°".replace(".", ",")
                    + (" (Gehrungsrichtung angenommen)" if t.get("richtung_angenommen") else ""))
    return lage, " · ".join(text)


def stange_zeichen(s):
    """Markierung einer Stange im Stangenbild und in den Werkstattpapieren, einmal je Stange statt je Teil
    (Patrick 22.10.2026): (Lage der Naht auf der Stange [°] oder None, Querschnitt oder None, Kurztext; leer =
    nichts anzuzeigen). Die Naht liegt bei allen Teilen mit fester Naht an derselben Stelle der Stange."""
    lagen, text, q = [], [], None
    for t in s["teile"]:
        q = q or t.get("querschnitt")
        lage, _ = teil_zeichen(t)
        if lage is not None:
            lagen.append(lage)
    lage = max(set(lagen), key=lagen.count) if lagen else None
    if lage is not None:
        text.append(f"Naht {lage:g}°".replace(".", ","))
    elif any(t.get("drehfreigabe") == opt.FEST for t in s["teile"]):
        text.append("Naht fest")
    if any(t.get("drehfreigabe") == opt.UNBEKANNT for t in s["teile"]):
        text.append("Naht unbekannt: nicht drehen")
    n = sum(1 for t in s["teile"] if t.get("drehung"))
    if n:
        text.append(f"{n} {'Teil' if n == 1 else 'Teile'} gedreht")
    if s.get("stangenende") or any(w.get("stangenende") for w in s.get("werkstuecke") or ()):
        text.append("Teil am Stangenende: Abfall vor dem letzten Teil abtrennen")
    if any(t.get("trennung") == "ganze Stange" for t in s["teile"]):
        text.append("ganze Stange ohne Trennschnitt")
    return lage, q, " · ".join(text)


def symbol_masse(q):
    """(Breite, Höhe) des Querschnitt-Symbols, größere Seite = 1; q wie optimierung.Gruppe.querschnitt."""
    if q and q[0] == "Kasten" and max(q[1], q[2]) > 0:
        return q[1] / max(q[1], q[2]), q[2] / max(q[1], q[2])
    return 1.0, 1.0


def naht_punkt(q, winkel):
    """Lage der Naht auf dem Rand des Querschnitt-Symbols: (x rechts, y oben) ab der Mitte, Maße wie symbol_masse."""
    x, y = math.sin(math.radians(winkel)), math.cos(math.radians(winkel))
    if not q or q[0] != "Kasten":
        return x / 2, y / 2
    b, h = symbol_masse(q)
    f = min(b / 2 / abs(x) if abs(x) > EPS else math.inf, h / 2 / abs(y) if abs(y) > EPS else math.inf)
    return x * f, y * f


def naht_strich(t, oben=0):
    """Naht eines Teils als Strich im Stangenbild (Patrick 22.10.2026): (Höhe von −1 = unten bis 1 = oben,
    sichtbar) oder None ohne feste Naht. oben: Winkel, der im Bild oben liegt (0 von der Seite, 270 von oben);
    sichtbar ist die Seite oben + 90° (von der Seite: 90°, von oben: 0°), die andere gestrichelt."""
    lage, _ = teil_zeichen(t)
    if lage is None:
        return None
    q = t.get("querschnitt")
    if q and q[0] == "Kasten" and oben % 180:
        q = ("Kasten", q[2], q[1])
    x, y = naht_punkt(q, lage - oben)
    return y / (symbol_masse(q)[1] / 2), x > -EPS


def gehrung_gespart(stange):
    """Durch ineinandergelegte Gehrungen gespartes Material einer Stange [mm] (schon in Rest und Ausnutzung)."""
    return sum(t.get("material_gespart") or 0 for t in stange["teile"])


def umriss(t):
    """x-Werte eines Teils im Stangenbild: (oben links, oben rechts, unten rechts, unten links) [mm]."""
    ka, kb = t.get("kante_a") or (0, 0), t.get("kante_b") or (0, 0)
    return t["von"] + ka[0], t["bis"] - kb[0], t["bis"] - kb[1], t["von"] + ka[1]


def _greif_3d(g, folge):
    """True, wenn hinter der Stange statt des Greiferrests das größere 3D-Greifmaß des letzten Teils frei bleibt."""
    return opt.hinten(g, folge) > g.greiferrest + EPS


def lage_text(t, drehung):
    """Lage eines Teils auf der Stange für Schnittplan und Werkstattpapiere."""
    gedreht = f"gedreht {drehung:g}°" if drehung else ""
    if getattr(t, "gewendet", False):
        return "gewendet (Ende B vorn)" + (f", {gedreht}" if gedreht else "")
    return gedreht or "normal"


def _folge_teile(g, folge, positionen, start=0.0):
    """Teile einer Stange bzw. eines Werkstücks ab Position start: (teile, verlust inkl. letztem Schnitt,
    gemeinsame Schnitte, Belegungstexte)."""
    pos = start + g.endbeschnitt
    vorher, verlust, teile, belegung, n_gem = None, 0.0, [], [], 0
    oben = opt.ansicht(g, folge)
    for t, drehung in folge:
        a_ger, b_ger, a_s, b_s = opt.lage(t, drehung)
        eingespart_mm, eingespart_e, ueberlappung = 0.0, 0, 0.0
        if t.ganz:          # ganze Stange: beide Endschnitte entfallen (Plan ArTube-Unterlagen A3)
            art = "ganze Stange"
            eingespart_mm, eingespart_e = a_s + b_s, 2
        elif vorher is None:
            art = "Stangenanfang"
        else:
            gap = opt.trennung_teile(g, vorher[2], vorher[3], t, drehung)
            gemeinsam = vorher[0] and a_ger
            art = "gemeinsamer Schnitt" if gemeinsam else "2 Schnitte"
            if gemeinsam:
                n_gem += 1
                eingespart_mm, eingespart_e = min(vorher[1], a_s), 1
            elif opt.ineinander(g, vorher[2], vorher[3], t, drehung):
                art = "Gehrung ineinander"
                ueberlappung = opt.trennung(g.kerf, g.abstand, False, False) - gap
            pos += gap
            verlust += gap
        teile.append(dict(index=t.zeile - ZEILE0, ref=schluessel(positionen[t.zeile - ZEILE0], t.zeile - ZEILE0),
                          pos=t.pos, artikel=t.artikel, laenge=t.laenge,
                          von=round(pos, 2), bis=round(pos + t.laenge, 2),
                          lage=lage_text(t, drehung), drehung=drehung,
                          drehfreigabe=t.drehung, naht=t.naht, trennung=art,
                          eingespart_mm=round(eingespart_mm, 1), eingespart_e=eingespart_e,
                          material_gespart=round(ueberlappung, 1), naht_text=naht_text(t)))
        if t.gewendet:                      # Wenden im Nesting: Ende B vorn (Schnittplan, Werkstattpapiere)
            teile[-1]["gewendet"] = True
        if g.querschnitt:                   # Querschnitt-Symbol mit Nahtlage im Stangenbild
            teile[-1]["querschnitt"] = list(g.querschnitt)
        if t.angenommen:                    # Richtung der Gehrung nicht angegeben (teil_zeichen)
            teile[-1]["richtung_angenommen"] = True
        if t.a_gehrung or t.b_gehrung:      # Schräge Enden im Stangenbild (Rücksprung oben/unten)
            teile[-1].update(ansicht="von oben" if oben else "von der Seite",
                             kante_a=[round(x, 1) for x in opt.kante(g, t.a_gehrung, drehung, oben)],
                             kante_b=[round(x, 1) for x in opt.kante(g, t.b_gehrung, drehung, oben)])
        pos += t.laenge
        vorher = (b_ger, b_s, t, drehung)
        belegung.append(f"{t.pos if t.pos is not None else t.artikel}×{t.laenge:g}")
    return teile, verlust + g.kerf, n_gem, belegung


def laenge_waehlen(vg, plaene, kopf, positionen, k, tabellen, einst, auto=False):
    """Lieferlänge, mit der eine Gruppe geplant wird (None = Stangenlänge des Angebots): die im Angebot übernommene
    Länge (kopf['laengenwahl']), ist die Stangenlänge des Angebots nicht lieferbar, die günstigste ausführbare
    andere; auto (Staffelpreise je Menge): die empfohlene."""
    if vg is None:
        return None
    gew = (kopf.get("laengenwahl") or {}).get(vg["schluessel"])
    gew_ok = gew is not None and gew in plaene and gew != vg["stange"] and not plaene[gew]["fehler"]
    if gew_ok and not auto and vg.get("zu_kurz"):    # Teil zu lang für die Stangenlänge: übernommene Länge gilt
        return gew
    if gew_ok and not auto:                         # von Hand gewählt: gilt vor der Automatik (Übersteuerung)
        return gew
    if gew is not None and gew == vg["stange"] and not auto and vg["basis_lieferbar"]:
        return None                                 # von Hand: bei der Stangenlänge des Angebots bleiben
    # Patrick 24.11.2026: die Lieferlänge selbst wählen – im Angebot und in jeder Staffel gleich, eine andere Länge
    # (z. B. 12 m mit Zuschnitt) nur bei echtem Gesamtkostenvorteil (laengen_bewerten)
    if auto or laenge_automatisch(einst) or not vg["basis_lieferbar"]:
        b = laengen_bewerten(vg, kopf, positionen, k, tabellen, einst)
        if b["empfehlung"] in (LAENGE_ALTERNATIVE, LAENGE_NUR_ALTERNATIVE) or not vg["basis_lieferbar"]:
            return b["beste"] if b["beste"] != vg["stange"] else None
        return None
    return gew if gew_ok else None


def _vorrat_eintragen(g, vorrat, folgen, uebrig, positionen, fehler, stangen, auswertung, nr):
    """Stangen, Auswertung und nicht eingeplante Teile einer Gruppe mit von Hand vorgegebenen Stangen (stangen_vorgabe)
    eintragen. Jede Stange hat ihre Länge (stange) und die Stangenlänge der Gruppe (grundlaenge). Ergebnis: letzte
    Stangennummer."""
    for laenge, folge in folgen:
        nr += 1
        h = opt.replace(g, stange=laenge)
        teile, verlust, n_gem, belegung = _folge_teile(h, folge, positionen)
        stangen.append(dict(nr=nr, profil=g.profil, werkstoff=g.werkstoff, oberflaeche=g.oberflaeche,
                            stange=laenge, grundlaenge=g.stange, end=g.endbeschnitt, greif=opt.hinten(h, folge),
                            greif_3d=_greif_3d(h, folge), stangenende=opt.am_stangenende(h, folge), verlust=round(verlust, 2), trennungen=len(folge),
                            gemeinsam=n_gem, belegung=" | ".join(belegung), teile=teile, vorgegeben=True))
    je_zeile = {}
    for t in uebrig:
        je_zeile.setdefault(t.zeile, []).append(t)
    for zeile, ts in je_zeile.items():
        p = positionen[zeile - ZEILE0]
        fehler.append(dict(index=zeile - ZEILE0, pos=p.get("pos"), artikel=ts[0].artikel, anzahl=len(ts),
                           grund=f"vorgegebene Stangen reichen nicht ({vorrat_text(vorrat)})"))
    genutzt = {}
    for laenge, _ in folgen:
        genutzt[laenge] = genutzt.get(laenge, 0) + 1
    lang = max(laenge for laenge, _ in vorrat)
    n = len(folgen)
    eingeplant = [t for _, f in folgen for t, _ in f]
    meter = sum(laenge for laenge, _ in folgen)
    auswertung.append(dict(
        profil=g.profil, werkstoff=g.werkstoff, oberflaeche=g.oberflaeche, stange=lang, grundlaenge=g.stange,
        teile=len(eingeplant), stangen=n, manuell=n,
        untergrenze=opt.untergrenze(opt.replace(g, stange=lang, teile=eingeplant)),
        ausnutzung_manuell=sum(t.laenge for t in eingeplant) / meter if meter else 0,
        gemeinsam=sum(opt.gemeinsame_schnitte(f) for _, f in folgen), vorgegeben=vorrat_text(vorrat),
        bewertung=f"Stangen von Hand vorgegeben: {vorrat_text(vorrat)}; genutzt "
                  + (vorrat_text(sorted(genutzt.items(), reverse=True)) or "keine")
                  + (f"; {len(uebrig)} Teil{'e' if len(uebrig) > 1 else ''} nicht eingeplant" if uebrig else "")))
    return nr


# ------------------------------------------------------------------ Nesting-Engine (Patrick 23.11.2026, nesting.py)
NESTING_HAND = "Hand"


def nesting_wahl(kopf, g, einst):
    """Strategie der Gruppe: 'A' … 'E', NESTING_HAND (Belegung von Hand) oder '' (bisherige Rechnung, Vorgabe).
    Je Abmessung aus kopf['nesting'] {laengen_schluessel: 'B' | 'bisher'}, sonst die Einstellung nesting_strategie.
    Kundenmaterial und Musterteile rechnen immer wie bisher."""
    from . import nesting
    if g.beistellung or g.muster:
        return ""
    schl = laengen_schluessel(gruppe_schluessel(g))
    if (kopf.get("stangen_hand") or {}).get(schl):
        return NESTING_HAND
    w = (kopf.get("nesting") or {}).get(schl)
    if w is None:
        w = (einst or {}).get("nesting_strategie") or "bisher"
    w = str(w).strip()
    w = "" if not w or w == "bisher" else w[:1].upper()
    return w if w in nesting.STRATEGIEN else ""


def reste_an(einst):
    """Reststücke in der Verschachtelung nur mit Lager UND Reststücken (Patrick 23.11.2026: nur optional)."""
    return (einst or {}).get("lager_aktiv") == "ja" and (einst or {}).get("reste_aktiv") == "ja"


def nesting_daten(g, info, kopf, positionen, k, tabellen, einst, m):
    """Eingaben der Nesting-Engine für eine Gruppe: dict(laengen=[nesting.Laenge] (lieferbar, ladbar, Preis je
    Lieferstange aus lieferstange_preis, None = fehlt), reste=[nesting.Rest] (nur reste_an: tabellen['lager_reste'],
    gleiche Abmessung, frei, Wert = Meterpreis der Stangenlänge × Länge × restwert_anteil), je_beladung (€ je geladene
    Stange), min_rest, min_nutz, mehrverschnitt, gewichte)."""
    from . import nesting
    maxw = _n((m or {}).get("max_stange"))
    # alle Lieferlängen der Abmessung (unabhängig vom Schalter laenge_vergleich), außer das Profil ist vom Vergleich
    # ausgenommen; Längen über der max. Stangenlänge der Maschine (Zuschnitt beim Lieferanten) mischt die Engine nicht
    zeilen = lieferlaengen(g.profil, g.werkstoff, k, tabellen, einst) if tabellen else []
    aus = ((k.profile.get(g.profil) or {}).get("laengenvergleich") or "").strip().lower() == "nein"
    ls = ([g.stange] if info is None or info.get("basis_lieferbar", True) else []) + \
        ([] if aus else [_n(z.get("laenge")) for z in zeilen]) + list((info or {}).get("alternativen") or [])
    ls = sorted({x for x in ls if not maxw or x <= maxw + EPS})
    gr = (g.profil, g.werkstoff, g.oberflaeche, g.stange)
    kgm = kg_je_m(g.profil, g.werkstoff, k)
    mindest = {_n(z.get("laenge")): int(_n(z.get("mindest_stangen"))) for z in zeilen}
    laengen = []
    for laenge in ls:
        preis, fehlt = lieferstange_preis(gr, laenge, laenge / 1000 * kgm if kgm is not None else None, kopf,
                                          positionen, k, tabellen, einst) if tabellen else (None, "ohne Preise")
        laengen.append(nesting.Laenge(laenge, None if fehlt else preis, mindest=mindest.get(laenge, 0)))
    reste = []
    if reste_an(einst):
        basis = next((x.preis for x in laengen if abs(x.laenge - g.stange) < EPS and x.preis is not None), None)
        if basis is None:
            basis = next(((x.preis / x.laenge) * g.stange for x in laengen if x.preis is not None), None)
        anteil = einstellung_wert(einst, "restwert_anteil")
        for z in (tabellen or {}).get("lager_reste") or ():
            if (z.get("profil"), z.get("werkstoff")) != (g.profil, g.werkstoff) or \
                    (str(z.get("oberflaeche") or "").strip().lower() in ("", "roh")) != (not g.oberflaeche) or \
                    (g.oberflaeche and z.get("oberflaeche") != g.oberflaeche):
                continue
            if (z.get("status") or "frei") != "frei" or _n(z.get("verfuegbar", 1)) < 1 or not _n(z.get("laenge")):
                continue
            laenge = _n(z["laenge"])
            reste.append(nesting.Rest(str(z.get("kennung")), laenge,
                                      basis / g.stange * laenge * anteil if basis is not None else 0.0, z.get("id")))
    je_ws = je_werkstueck_kosten(kopf, k, tabellen, sn=any(t.drehung == opt.FEST for t in g.teile))[0] \
        if tabellen else 0.0
    # Lieferlängen über der Beladelänge (z. B. 12 m): der Lieferant schneidet zu, bezahlt wird immer die ganze Stange
    # (Patrick 23.11.2026); gerechnet mit variante_planen wie im Vergleich der Lieferlängen
    # Ohne eigene Zeilen in 'Lieferlängen' gelten für die Strategien die Standardlängen: Stangenlänge des Angebots
    # (6 m) und laenge_auto (12 m) – auch bei kleinen Profilen (Patrick 23.11.2026: „6 Meter und Zuschnitte aus
    # 12 Meter bei Berechnung der ganzen 12-Meter-Stange“). Der bisherige Plan bleibt davon unberührt.
    auto = _n(einstellung_wert(einst, "laenge_auto")) if tabellen and not aus and \
        not any(not z.get("automatisch") for z in zeilen) else 0.0
    if auto and (not maxw or auto <= maxw + EPS) and all(abs(auto - x.laenge) > EPS for x in laengen):
        preis, fehlt = lieferstange_preis(gr, auto, auto / 1000 * kgm if kgm is not None else None, kopf,
                                          positionen, k, tabellen, einst)
        laengen.append(nesting.Laenge(auto, None if fehlt else preis))
        laengen.sort(key=lambda x: x.laenge)
    zuschnitt = []
    if maxw and not aus:
        for laenge in sorted({_n(z.get("laenge")) for z in zeilen if _n(z.get("laenge")) > maxw + EPS}
                             | ({auto} if auto > maxw + EPS else set())):
            preis, fehlt = lieferstange_preis(gr, laenge, laenge / 1000 * kgm if kgm is not None else None, kopf,
                                              positionen, k, tabellen, einst)
            zuschnitt.append(nesting.Laenge(laenge, None if fehlt else preis, mindest=mindest.get(laenge, 0)))
    je_zs = _n(einstellung_wert(einst, "zuschnitt_kosten")) if neue_preisregeln(einst) else 0.0
    return dict(laengen=laengen, reste=reste, je_beladung=je_ws, zuschnitt=zuschnitt, je_zuschnitt=je_zs,
                par=laenge_parameter(kopf, k, tabellen, einst, naht=any(t.drehung == opt.FEST for t in g.teile)),
                min_rest=einstellung_wert(einst, "rest_min_laenge"),
                min_nutz=einstellung_wert(einst, "rest_min_nutz"),
                mehrverschnitt=einstellung_wert(einst, "muster_mehrverschnitt") or 0.02,
                gewichte=dict(belegung=einstellung_wert(einst, "nesting_eur_belegung"), rest_mm=0.0,
                              **nesting_gewichte_x(g, kopf, positionen, k, tabellen, einst, m)))


def nesting_gewichte_x(g, kopf, positionen, k, tabellen, einst, m):
    """Gewichte der Mehrzielbewertung (Strategie X, Patrick 25.11.2026): € je Artikelwechsel, € je Teil im
    Zwischenlager, € je Minute Schneidzeit (Stundensatz der Maschine / 60, wenn eingeschaltet), Satzzahl (0 =
    automatisch) und die Zeitwerte der Maschinenzeit (nesting.maschinenzeit) oder None ohne Schneiddaten."""
    zeit = nesting_zeitwerte(g, kopf, positionen, k, tabellen, m)
    minute = _n((m or {}).get("stundensatz")) / 60 if einstellung_wert(einst, "nesting_zeit_bewerten") == "ja" else 0.0
    return dict(artikelwechsel=_n(einstellung_wert(einst, "nesting_eur_artikelwechsel")),
                zwischenlager=_n(einstellung_wert(einst, "nesting_eur_zwischenlager")), minute=round(minute, 6),
                saetze=int(_n(einstellung_wert(einst, "nesting_saetze"))), zeit=zeit)


def nesting_zeitwerte(g, kopf, positionen, k, tabellen, m):
    """(s je Stangenwechsel, s je mm Trennschnitt, s je Schnitt für Einstiche) aus Maschine und den Schneiddaten der
    ersten Position der Gruppe (Vorschub groß, Einstechzeit) – eine Schätzung für den Strategievergleich; None ohne
    Schneiddaten."""
    try:
        wechsel = stangenwechsel_zeiten(m or {})[1 if any(t.drehung == opt.FEST for t in g.teile) else 0]
        p = positionen[g.teile[0].zeile - ZEILE0]
        _, v, _ = schneidzeit(p, kopf_von(p, kopf), wand_position(p, k), tabellen, k)
        h = _n(v[0])
        if not h:
            return None
        pr = (k.profile.get(g.profil) if k is not None else None) or {}
        return (round(wechsel, 3), round(60.0 / h, 6), round(einstiche_ende(pr.get("form")) * _n(v[4]), 3))
    except Exception:       # noqa: BLE001 – ohne Schneiddaten keine Zeitschätzung
        return None


def nesting_planen(g, wahl, daten, bisher=None):
    """Plan der Strategie wahl für die Gruppe (nesting.planen); C ohne Reststücke rechnet wie B."""
    from . import nesting
    if wahl == nesting.C and not daten["reste"]:
        wahl = nesting.B
    bisher_st = [(g.stange, f, "") for f in bisher] if bisher else None
    return nesting.planen(g, wahl, daten["laengen"], daten["reste"], daten["je_beladung"], daten["min_rest"],
                          daten["min_nutz"], daten["mehrverschnitt"], bisher_st, daten["gewichte"])


def hand_planen(g, hand, daten, positionen):
    """Belegung von Hand (Nesting-Arbeitsplatz): hand = [{laenge, rest, teile: [[ref, Länge], …]}]. Jede Stange wird
    mit den noch vorhandenen Teilen derselben Kennung belegt und geprüft (passt sie nicht mehr, z. B. Teil geändert,
    oder ist das Reststück weg, wird sie aufgelöst); übrige Teile plant die Strategie B. Ergebnis (nesting.Plan,
    Zahl fester Stangen, Zahl aufgelöster Stangen)."""
    from . import nesting
    vorrat = {}
    for t in opt.sortiert(g.teile):
        vorrat.setdefault((schluessel(positionen[t.zeile - ZEILE0], t.zeile - ZEILE0), round(t.laenge, 2)),
                          []).append(t)
    reste = {r.kennung: r for r in daten["reste"]}
    laengen = {x.laenge for x in daten["laengen"]}
    fest, aufgeloest, gesehen = [], 0, set()
    for st in hand or ():
        laenge, rest = _n(st.get("laenge")), str(st.get("rest") or "")
        teile, dreh = [], []
        for x in st.get("teile") or ():
            ref, ln = x[0], x[1]
            liste = vorrat.get((ref, round(_n(ln), 2)))
            if liste:
                teile.append(liste.pop(0))
                dreh.append(x[2] if len(x) > 2 else 0)
        ok = bool(teile) and (rest in reste and abs(reste[rest].laenge - laenge) < EPS and rest not in gesehen
                              if rest else laenge in laengen)
        folge = None
        if ok and st.get("fest"):       # Teile frei verschoben (Nesting-Arbeitsplatz 2.0): Reihenfolge bleibt
            folge, _ = nesting.folge_fest(g, laenge, teile, dreh)
            ok = folge is not None
        elif ok:
            ok = nesting.passt_auf(g, laenge, teile)
        if not ok:
            aufgeloest += 1
            for t in teile:
                vorrat[(schluessel(positionen[t.zeile - ZEILE0], t.zeile - ZEILE0), round(t.laenge, 2))].append(t)
            continue
        if rest:
            gesehen.add(rest)
        fest.append((laenge, folge if folge is not None else nesting._folge(g, laenge, teile), rest))
    uebrig_t = [t for liste in vorrat.values() for t in liste]
    neu, uebrig = [], []
    if uebrig_t:
        h = opt.replace(g, teile=uebrig_t, bewiesen=False, schranke=0)
        d = dict(daten, reste=[r for r in daten["reste"] if r.kennung not in gesehen])
        p = nesting_planen(h, nesting.B, d)
        if p is None:
            uebrig = uebrig_t
        else:
            neu, uebrig = p.stangen, p.uebrig
    stangen = fest + neu
    nesting.pruefe(g, stangen, uebrig, daten["laengen"], daten["reste"])
    w = nesting.kennzahlen(g, stangen, uebrig, daten["laengen"], daten["reste"], daten["je_beladung"],
                           daten["min_rest"], daten["min_nutz"])
    return nesting.Plan(NESTING_HAND, stangen, uebrig, w, "Belegung von Hand"), len(fest), aufgeloest


NESTING_SCHWANZ = 6        # so viele am schwächsten belegte Lieferstangen mit Zuschnitt werden höchstens ersetzt


def nesting_zuschnitt(g, plan, wahl, daten, m, saege, puffer=0.0):
    """Lieferlänge mit Zuschnitt (z. B. 12 m) gegen den Plan der Strategie: je Länge die ganze Zuschnitt-Variante
    (variante_planen) und Mischungen, in denen die 1 … NESTING_SCHWANZ am schwächsten belegten Lieferstangen durch
    einen Plan der Strategie B auf den ladbaren Längen ersetzt werden. Bewertet wie die Strategie: A Millimeter
    (ganze Lieferstange), B/E Einkauf + Beladungen + Zuschnitte, D Beladungen; C und Belegung von Hand nie.
    Ergebnis: None (Plan bleibt) oder dict(laenge, v=Variante mit den verbleibenden Lieferstangen, plan=Restplan
    oder None, werte=dict(einkauf, gekauft_mm, beladungen, zuschnitte, gesamt), vorteil=laenge_vorteil).
    Gibt es einen Plan auf ladbaren Längen, gilt der Zuschnitt in JEDER Strategie nur mit echtem Gesamtkostenvorteil
    (laenge_vorteil, dieselbe Entscheidung wie im Lieferlängen-Vergleich; Patrick 24.11.2026)."""
    from . import nesting
    if wahl not in (nesting.A, nesting.B, nesting.D, nesting.E) or not daten.get("zuschnitt"):
        return None

    def bewertung(w):
        if wahl == nesting.A:
            return (w["gekauft_mm"], w["beladungen"])
        if wahl == nesting.D:
            return (w["beladungen"], w["gekauft_mm"])
        return (w["gesamt"] if w["gesamt"] is not None else math.inf, w["gekauft_mm"])
    je_ws, je_zs = daten["je_beladung"], daten["je_zuschnitt"]
    par = daten.get("par") or dict(handling=0.0, handling_ab=0.0, min_eur=0.0, min_anteil=0.0)

    def plan_werte(p):
        if p is None:
            return dict(einkauf=0.0, gekauft_mm=0.0, beladungen=0, zuschnitte=0, gesamt=0.0)
        w = p.werte
        hd = par["handling"] * lange_stangen([laenge for laenge, _, r in p.stangen if not r], par)
        return dict(einkauf=w["einkauf"], gekauft_mm=w["gekauft_mm"], beladungen=w["beladungen"], zuschnitte=0,
                    gesamt=None if w["einkauf"] is None else w["einkauf"] + je_ws * w["beladungen"] + hd)
    beste = (bewertung(plan_werte(plan)) if plan is not None else (math.inf,), None)
    for x in daten["zuschnitt"]:
        v = variante_planen(g, x.laenge, m, saege, puffer)
        if v["fehler"] or not v["stangen"]:
            continue
        reihe = sorted(v["stangen"], key=lambda st: (sum(t.laenge for _, f in st for t, _ in f), len(st)))
        for k in range(0, min(NESTING_SCHWANZ, len(reihe) - 1) + 1):
            behalten, weg = reihe[k:], reihe[:k]
            if x.mindest and len(behalten) < x.mindest:
                continue
            rest_p = None
            if weg:
                h = opt.replace(g, teile=[t for st in weg for _, f in st for t, _ in f], bewiesen=False, schranke=0)
                rest_p = nesting_planen(h, nesting.B, dict(daten, reste=[]))
                if rest_p is None or rest_p.uebrig:
                    continue
            vk = dict(v, stangen=behalten)
            kz = variante_kennzahlen(g, vk, saege)
            rw = plan_werte(rest_p)
            einkauf = None if x.preis is None or rw["einkauf"] is None else x.preis * len(behalten) + rw["einkauf"]
            hd = par["handling"] * lange_stangen([x.laenge] * len(behalten), par)
            w = dict(einkauf=einkauf, gekauft_mm=x.laenge * len(behalten) + rw["gekauft_mm"],
                     beladungen=kz["werkstuecke"] + rw["beladungen"], zuschnitte=kz["zuschnitte"],
                     gesamt=None if einkauf is None or rw["gesamt"] is None else
                     einkauf + je_ws * kz["werkstuecke"] + je_zs * kz["zuschnitte"] + hd + rw["gesamt"]
                     - (rw["einkauf"] or 0.0))
            b = bewertung(w)
            if b < beste[0]:
                beste = (b, dict(laenge=x.laenge, v=vk, plan=rest_p, werte=w))
    if beste[1] is None:
        return None
    if plan is not None:            # 12 m nur mit echtem Gesamtkostenvorteil, in jeder Strategie
        vt = laenge_vorteil(plan_werte(plan)["gesamt"], beste[1]["werte"]["gesamt"], par)
        if not vt["lohnt"]:
            return None
        beste[1]["vorteil"] = vt
    return beste[1]


NESTING_WERTE = ("einkauf", "kalkulatorisch", "gekauft_mm", "rest_eingesetzt_mm", "teile_mm", "schnitt_mm",
                 "rest_verwertbar_mm", "verschnitt_mm", "ausnutzung", "beladungen", "belegungen", "reste")


def _nesting_eintragen(g, plan, text, positionen, fehler, stangen, auswertung, nr, reste=(), zs=None, saege=0.0,
                       strategie=None):
    """Stangen und Auswertung einer Gruppe mit Nesting-Plan eintragen (wie _vorrat_eintragen): je Stange ihre Länge
    (stange), die Stangenlänge der Gruppe (grundlaenge), die Strategie (nesting) und bei einem Reststück dessen
    Kennung (rest) und kalkulatorischer Wert (rest_wert, Einkauf 0 €). zs (nesting_zuschnitt): zuerst die
    Lieferstangen mit Zuschnitt (wie _variante_stangen), plan ist dann der Restplan oder None. Ergebnis: letzte
    Stangennummer."""
    wert = {r.kennung: r.wert for r in reste}
    strategie = strategie or plan.strategie
    s0 = len(stangen)
    n_gem_zs = 0
    if zs:
        neu, n_gem_zs = _variante_stangen(g, zs["v"], zs["laenge"], positionen, saege, nr)
        for x in neu:
            x["nesting"] = strategie
        stangen += neu
        nr += len(neu)
    if plan is None:
        plan_stangen, uebrig, werte = [], [], {}
    else:
        plan_stangen, uebrig, werte = plan.stangen, plan.uebrig, plan.werte
    for laenge, folge, rest in plan_stangen:
        nr += 1
        h = opt.replace(g, stange=laenge)
        teile, verlust, n_gem, belegung = _folge_teile(h, folge, positionen)
        s = dict(nr=nr, profil=g.profil, werkstoff=g.werkstoff, oberflaeche=g.oberflaeche, stange=laenge,
                 grundlaenge=g.stange, end=g.endbeschnitt, greif=opt.hinten(h, folge), greif_3d=_greif_3d(h, folge),
                 stangenende=opt.am_stangenende(h, folge), verlust=round(verlust, 2), trennungen=len(folge),
                 gemeinsam=n_gem, belegung=" | ".join(belegung), teile=teile, nesting=strategie)
        if rest:
            s.update(rest=rest, rest_wert=round(wert.get(rest, 0.0), 4))
        stangen.append(s)
    je_zeile = {}
    for t in uebrig:
        je_zeile.setdefault(t.zeile, []).append(t)
    for zeile, ts in je_zeile.items():
        p = positionen[zeile - ZEILE0]
        fehler.append(dict(index=zeile - ZEILE0, pos=p.get("pos"), artikel=ts[0].artikel, anzahl=len(ts),
                           grund="passt auf keine lieferbare Länge (Verschachtelung)"))
    eingeplant = [t for _, f, _ in plan_stangen for t, _ in f] + \
        [t for st in (zs["v"]["stangen"] if zs else ()) for _, f in st for t, _ in f]
    lang = max([laenge for laenge, _, _ in plan_stangen] + ([zs["laenge"]] if zs else []), default=g.stange)
    man = opt.manuell(g)
    nw = {n: werte.get(n) for n in NESTING_WERTE}
    if zs:
        nw.update(zs["werte"], zuschnitt_laenge=zs["laenge"], zuschnitt_stangen=len(zs["v"]["stangen"]))
    unter = opt.untergrenze(opt.replace(g, stange=lang, teile=eingeplant)) if eingeplant and not zs else len(
        stangen) - s0
    auswertung.append(dict(
        profil=g.profil, werkstoff=g.werkstoff, oberflaeche=g.oberflaeche, stange=lang, grundlaenge=g.stange,
        teile=len(eingeplant), stangen=len(stangen) - s0, manuell=len(man), untergrenze=unter,
        ausnutzung_manuell=(sum(t.laenge for t in g.teile) / (len(man) * g.stange)) if man else 0,
        gemeinsam=sum(opt.gemeinsame_schnitte(f) for _, f, _ in plan_stangen) + n_gem_zs, nesting=strategie,
        nesting_werte=nw, bewertung=text))
    return nr


def _beistellung_markieren(g, zeilen):
    """Stangen und Auswertung einer Gruppe mit Kundenmaterial kennzeichnen (beistellung='Kunde'), Musterteile mit
    muster=True, Gruppen einer abweichenden Maschine mit maschine=ID."""
    if g.beistellung:
        for x in zeilen:
            x["beistellung"] = g.beistellung
    if g.muster:
        for x in zeilen:
            x["muster"] = True
    if getattr(g, "maschine", ""):      # MACH-006: Gruppe auf einer vom Angebotskopf abweichenden Maschine
        for x in zeilen:
            x["maschine"] = g.maschine


def _variante_stangen(g, v, gewaehlt, positionen, saege, nr, laengen=None):
    """Stangen (wie optimieren) einer mit Lieferlänge gewaehlt geplanten Gruppe (variante_planen); laengen = je
    Lieferstange ihre Länge (Vorschlag Mischen), sonst alle gewaehlt. Ergebnis (Stangen ab Nummer nr + 1,
    gemeinsame Schnitte)."""
    stangen, n_gem_gruppe = [], 0
    for lieferstange, lb in zip(v["stangen"], laengen or [gewaehlt] * len(v["stangen"])):
        nr += 1
        if not v["zuschnitt"] or lb != gewaehlt:         # ganze Stange (beim Mischen: Stangenlänge des Angebots)
            folge = lieferstange[0][1]
            teile, verlust, n_gem, belegung = _folge_teile(g, folge, positionen)
            n_gem_gruppe += n_gem
            stangen.append(dict(nr=nr, profil=g.profil, werkstoff=g.werkstoff, oberflaeche=g.oberflaeche,
                                stange=lb, grundlaenge=g.stange, end=g.endbeschnitt,
                                greif=opt.hinten(g, folge), greif_3d=_greif_3d(g, folge), stangenende=opt.am_stangenende(g, folge), verlust=round(verlust, 2), trennungen=len(folge),
                                gemeinsam=n_gem, belegung=" | ".join(belegung), teile=teile))
            continue
        start, teile, verlust, n_gem, belegung, ws = 0.0, [], 0.0, 0, [], []
        for j, (laenge, folge) in enumerate(lieferstange, start=1):
            if j > 1:
                start += saege
                verlust += saege
            t_ws, v_ws, g_ws, b_ws = _folge_teile(g, folge, positionen, start)
            for t in t_ws:
                t["werkstueck"] = j
            # Aufrundung des Werkstücks auf ganze mm zählt zum Verlust; der Greiferrest bleibt frei
            verlust += v_ws + (laenge - g.endbeschnitt - sum(t.laenge for t, _ in folge) - v_ws
                               - opt.hinten(g, folge))
            ws.append(dict(nr=j, von=round(start, 2), bis=round(start + laenge, 2), laenge=laenge,
                           end=g.endbeschnitt, greif=opt.hinten(g, folge), greif_3d=_greif_3d(g, folge), stangenende=opt.am_stangenende(g, folge)))
            teile += t_ws
            n_gem += g_ws
            belegung.append(f"W{j} {mm_text(laenge)}: " + " | ".join(b_ws))
            start += laenge
        n_gem_gruppe += n_gem
        rest = gewaehlt - start
        stangen.append(dict(nr=nr, profil=g.profil, werkstoff=g.werkstoff, oberflaeche=g.oberflaeche,
                            stange=gewaehlt, grundlaenge=g.stange, end=g.endbeschnitt * len(ws),
                            greif=sum(w_["greif"] for w_ in ws), verlust=round(verlust, 2), trennungen=len(teile),
                            gemeinsam=n_gem, belegung=" || ".join(belegung), teile=teile, werkstuecke=ws,
                            zuschnitt=f"Zuschnitt beim Lieferanten: {' + '.join(mm_text(w['laenge']) for w in ws)}"
                                      f" mm, Rest {mm_text(max(rest - (saege if rest > saege else rest), 0))} mm"))
    return stangen, n_gem_gruppe


class Abbruch(Exception):
    """Optimierung vom Benutzer abgebrochen (fortschritt hat sie ausgelöst); es wird nichts gespeichert."""


def optimieren(kopf, positionen, k, tabellen=None, einst=None, auto=False, fortschritt=None, frueher=None):
    # Zeitwächter (Performance-Plan 15.12.2026, P0): Schritte auch im Hintergrund-Faden; misst nur
    with tempo.abschnitt("Optimieren"), \
            diagnose.messen("Optimieren", (kopf, positionen, einst, auto, frueher, id(k), id(tabellen))):
        return _optimieren_ganz(kopf, positionen, k, tabellen, einst, auto, fortschritt, frueher)


def _optimieren_ganz(kopf, positionen, k, tabellen=None, einst=None, auto=False, fortschritt=None, frueher=None):
    """Optimiert das Angebot. Ergebnis (als JSON speicherbar):
    {'stangen': [...], 'auswertung': [...], 'fehler': [...], 'neue_profile': [...], 'kennung': str,
     'laengen': [Vergleich der Lieferlängen je Gruppe (laengen_vergleich_gruppe) mit 'gewaehlt' = geplante
     Lieferlänge oder None, nur wenn es Lieferlängen gibt]}
    Je Stange: nr, profil, werkstoff, stange, end, greif, verlust, trennungen, gemeinsam, belegung (Text),
    teile: [{index, pos, artikel, laenge, von, bis, lage, trennung, eingespart_mm, eingespart_e, drehung,
    drehfreigabe, naht, naht_text, material_gespart, querschnitt (Rund-, Quadrat- und Rechteckrohr, wie
    optimierung.Gruppe.querschnitt)}], bei schrägen Enden mit Richtung zusätzlich ansicht, kante_a
    und kante_b (Rücksprung der Schnittkante oben/unten im Stangenbild, umriss).
    Mit einer anderen Lieferlänge geplante Stangen haben dazu grundlaenge (Stangenlänge des Angebots, Schlüssel der
    Gruppe); kommen sie vom Lieferanten zugeschnitten, zusätzlich werkstuecke [{nr, von, bis, laenge, end, greif}]
    (je Werkstück eine Beladung der Maschine), zuschnitt (Text) und je Teil werkstueck (Nummer).
    auto: Lieferlänge je Gruppe nach der Empfehlung (Staffelpreise), sonst nur übernommene Längen.
    fortschritt(schritt, schritte, text): wird vor jeder Gruppe aufgerufen (Fortschrittsanzeige); löst sie Abbruch
    aus, endet die Optimierung ohne Ergebnis. Die Rechnung selbst ist dieselbe.
    frueher: bisheriges Ergebnis des Angebots (CAM-006 stabile Stangenpläne, optimierung.stabil): bei leicht
    geänderter Menge bleiben die Stangen so weit wie möglich belegt wie bisher, nie mit mehr Stangen; None = neu."""
    with tempo.abschnitt("Optimieren: Gruppen bilden"):
        gruppen, fehler, neue_profile = gruppen_bilden(kopf, positionen, k, tabellen, einst)
    melden = fortschritt or (lambda *_: None)
    schritte = 2 * len(gruppen)
    m = maschine(kopf, k)
    saege = _n(einstellung_wert(einst, "zuschnitt_verlust"))
    # von Hand vorgegebene Stangen je Gruppe (stangen_vorgabe): kein Vergleich der Lieferlängen
    vorraete = [stangen_vorgabe(kopf, gruppe_schluessel(g), (maschine_gruppe(g, m, k) or {}).get("max_stange"))
                for g in gruppen]
    # Kundenmaterial: kommt in der Stangenlänge des Angebots, kein Vergleich der Lieferlängen
    with tempo.abschnitt("Optimieren: Lieferlängen vorbereiten"):
        infos = [laengen_info(g, k, tabellen, maschine_gruppe(g, m, k), einst) if tabellen and not g.beistellung and not g.muster and not v else None
                 for g, v in zip(gruppen, vorraete)]
    # Große Angebote: alle Schnittpläne vorab auf Hilfsprozessen (parallel.py, gleiches Ergebnis)
    with tempo.abschnitt("Optimieren: Schnittpläne vorrechnen (Hilfsprozesse)"):
        opt.vorgerechnet.gruppen = parallel.vorrechnen(
            _auftraege([g for g, v in zip(gruppen, vorraete) if not v], [i for i, v in zip(infos, vorraete) if not v], m,
                       saege, einst, k),
            lambda fertig, alle: melden(fertig * len(gruppen) // alle, schritte, f"Schnittpläne: {fertig} von {alle} gerechnet"))
    try:
        return _optimieren(kopf, positionen, k, tabellen, einst, auto, gruppen, fehler, neue_profile, melden, m, saege,
                           infos, vorraete, frueher)
    finally:
        opt.vorgerechnet.gruppen = None


def _auftraege(gruppen, infos, m0, saege, einst, k=None):
    """Alle Gruppen, die optimieren gleich mit optimierung.optimiere rechnet: Stangenlänge des Angebots, andere
    Lieferlängen (variante_gruppe, mit Zuschnitt je Ziel-Werkstücklänge wie variante_planen) und der Vergleich ohne
    Drehung (optimierung.ohne_drehung_gruppe). Gruppen einer abweichenden Maschine mit deren Grenzen."""
    out = []
    puffer = _n(einstellung_wert(einst, "zuschnitt_puffer"))
    for g, i in zip(gruppen, infos):
        m = maschine_gruppe(g, m0, k)
        maxw = _n((m or {}).get("max_stange"))
        if i is None or i["basis_lieferbar"]:
            out.append(g)
            h = opt.ohne_drehung_gruppe(g)
            if h is not None:
                out.append(h)
        for laenge in (i or {}).get("alternativen") or []:
            if maxw and laenge > maxw + EPS:
                minw = min(_n((m or {}).get("min_stange")), maxw)
                out += [h for _, h in opt.zuschnitt_gruppen(g, laenge, maxw, saege, minw, puffer)]
                continue
            h = variante_gruppe(g, laenge, m)
            if h is not None:
                out.append(h)
    return out


def _frueher_je_gruppe(frueher):
    """Bisherige Stangen je Stangengruppe als Listen von Kennungen (Bezug auf die Position, Länge); nur Stangen in
    der Stangenlänge der Gruppe (ohne andere Lieferlänge, ohne Zuschnitt)."""
    out = {}
    for s in (frueher or {}).get("stangen") or ():
        if s.get("grundlaenge") or s.get("werkstuecke") or not s.get("teile"):
            continue
        out.setdefault(gruppe_der_stange(s), []).append(
            [(t.get("ref"), round(_n(t.get("laenge")), 2)) for t in s["teile"]])
    return out


def _optimieren(kopf, positionen, k, tabellen, einst, auto, gruppen, fehler, neue_profile, melden, m, saege, infos,
                vorraete, frueher=None):
    schritte = 2 * len(gruppen)
    folgen_je_gruppe, stabil = [], {}
    bisher = _frueher_je_gruppe(frueher)

    def kennung(t):
        return schluessel(positionen[t.zeile - ZEILE0], t.zeile - ZEILE0), round(t.laenge, 2)
    for n, (g, i, v) in enumerate(zip(gruppen, infos, vorraete)):
        melden(n, schritte, f"Schnittplan {g.profil} / {g.werkstoff}")
        with tempo.abschnitt(f"Optimieren: Schnittplan {g.profil} / {g.werkstoff} ({len(g.teile)} Teile)"):
            if v:
                plan = opt.vorrat_planen(g, v)
                opt.pruefe_vorrat(g, v, *plan)
                folgen_je_gruppe.append(plan)
                continue
            folgen = opt.optimiere(g) if i is None or i["basis_lieferbar"] else None
            alt = bisher.get(gruppe_schluessel(g)) if folgen else None
            if alt:
                folgen, stabil[n] = opt.stabil(g, folgen, alt, kennung)
            folgen_je_gruppe.append(folgen)
    mit = [(g, f) for g, f, v in zip(gruppen, folgen_je_gruppe, vorraete) if f is not None and not v]
    with tempo.abschnitt("Optimieren: Kontrolle"):
        opt.pruefe([g for g, _ in mit], [f for _, f in mit])
    stangen, auswertung, laengen, nr = [], [], [], 0
    uhr = None          # Zeitwächter: Dauer je Gruppe (P0 15.12.2026), misst nur
    for n, (g, folgen, vorrat, info) in enumerate(zip(gruppen, folgen_je_gruppe, vorraete, infos)):
        uhr = tempo.weiter(uhr, f"Optimieren: Lieferlängen und Auswertung {g.profil} / {g.werkstoff}")
        melden(len(gruppen) + n, schritte, f"Lieferlängen und Auswertung {g.profil} / {g.werkstoff}")
        s0, a0 = len(stangen), len(auswertung)
        if vorrat:
            nr = _vorrat_eintragen(g, vorrat, *folgen, positionen, fehler, stangen, auswertung, nr)
            _beistellung_markieren(g, stangen[s0:] + auswertung[a0:])
            continue
        wahl = nesting_wahl(kopf, g, einst)
        if wahl:        # Nesting-Engine: Strategie bzw. Belegung von Hand je Abmessung (Patrick 23.11.2026)
            from . import nesting
            daten = nesting_daten(g, info, kopf, positionen, k, tabellen, einst, maschine_gruppe(g, m, k))
            if wahl == NESTING_HAND:
                plan, n_fest, n_weg = hand_planen(g, kopf["stangen_hand"][laengen_schluessel(gruppe_schluessel(g))],
                                                  daten, positionen)
                text = (f"Belegung von Hand: {n_fest} Stange{'n' if n_fest != 1 else ''} wie festgelegt, "
                        f"{len(plan.stangen) - n_fest} neu geplant"
                        + (f", {n_weg} aufgelöst (Teile oder Reststück geändert)" if n_weg else ""))
            else:
                plan = nesting_planen(g, wahl, daten, folgen) if daten["laengen"] else None
                text = None
            zs = nesting_zuschnitt(g, plan, wahl, daten, maschine_gruppe(g, m, k), saege,
                                   _n(einstellung_wert(einst, "zuschnitt_puffer"))) if wahl != NESTING_HAND else None
            if plan is not None or zs:
                if text is None:
                    rp = zs["plan"] if zs else plan
                    teile_t = []
                    if zs:
                        teile_t.append(f"{len(zs['v']['stangen'])} × {m_text(zs['laenge'])} m mit Zuschnitt")
                    if rp is not None:
                        teile_t.append(nesting.laengen_text(rp.werte["je_laenge"]))
                        if rp.werte["reste"]:
                            teile_t.append(f"{rp.werte['reste']} Reststück{'e' if rp.werte['reste'] > 1 else ''}")
                    text = f"Verschachtelung {wahl} {nesting.STRATEGIEN[wahl]}: " + " + ".join(
                        x for x in teile_t if x and x != "keine")
                    if rp is not None and not zs:
                        text += f", Ausnutzung {zahl(100 * rp.werte['ausnutzung'], 1)} %"
                nr = _nesting_eintragen(g, zs["plan"] if zs else plan, text, positionen, fehler, stangen, auswertung,
                                        nr, daten["reste"], zs, saege, wahl)
                continue
        with tempo.abschnitt("Optimieren: Lieferlängen vergleichen"):    # Performance-Plan P2: Teilschritte
            vg, plaene = (laengen_vergleich_gruppe(g, k, tabellen, maschine_gruppe(g, m, k), saege, folgen, einst, info)
                          if info is not None else (None, {}))
        gewaehlt = laenge_waehlen(vg, plaene, kopf, positionen, k, tabellen, einst, auto)
        if vg is not None:
            laengen.append(dict(vg, gewaehlt=gewaehlt))
        if folgen is None and gewaehlt is None:          # nichts lieferbar und ausführbar
            for t in g.teile:
                if not any(f["index"] == t.zeile - ZEILE0 for f in fehler):
                    p = positionen[t.zeile - ZEILE0]
                    fehler.append(dict(index=t.zeile - ZEILE0, pos=p.get("pos"), artikel=t.artikel,
                                       anzahl=sum(1 for x in g.teile if x.zeile == t.zeile),
                                       grund="keine lieferbare Stangenlänge ausführbar (Lieferlängen)"))
            continue
        if gewaehlt is None:
            arm_text = ""
            grenze = einstellung_wert((tabellen or {}).get("einstellungen"), "muster_mehrverschnitt")
            with tempo.abschnitt("Optimieren: wenige Belegungen"):
                arm = opt.musterarm(g, folgen, grenze) if grenze > 0 else None
            if arm:              # Plan PROfirst H1: weniger verschiedene Belegungen bei kleinem Mehrverschnitt
                mehr = len(arm) - len(folgen)
                arm_text = (f", {opt.belegungen(arm)} statt {opt.belegungen(folgen)} verschiedene Belegungen"
                            + (f" (+{mehr} Stange{'n' if mehr > 1 else ''})" if mehr else " (gleiche Stangenzahl)"))
                folgen = arm
            elif stabil.get(n):
                arm_text = f", Plan stabil: {stabil[n]} von {len(folgen)} Stangen belegt wie bisher"
            for folge in folgen:
                nr += 1
                teile, verlust, n_gem, belegung = _folge_teile(g, folge, positionen)
                stangen.append(dict(nr=nr, profil=g.profil, werkstoff=g.werkstoff, oberflaeche=g.oberflaeche,
                                    stange=g.stange, end=g.endbeschnitt,
                                    greif=opt.hinten(g, folge), greif_3d=_greif_3d(g, folge), stangenende=opt.am_stangenende(g, folge), verlust=round(verlust, 2), trennungen=len(folge),
                                    gemeinsam=n_gem, belegung=" | ".join(belegung), teile=teile))
            with tempo.abschnitt("Optimieren: Vergleich von Hand, ohne Drehung, Wenden"):
                man = opt.manuell(g)
                ohne = opt.ohne_drehung(g)
                wende_text, n_gew = wenden_vergleich(g, folgen)
            gespart = sum(gehrung_gespart(s) for s in stangen[s0:])
            auswertung.append(dict(profil=g.profil, werkstoff=g.werkstoff, oberflaeche=g.oberflaeche, stange=g.stange,
                                   teile=len(g.teile),
                                   stangen=len(folgen), manuell=len(man), untergrenze=opt.untergrenze(g),
                                   ausnutzung_manuell=(sum(t.laenge for t in g.teile) / (len(man) * g.stange)
                                                       if man else 0),
                                   gemeinsam=sum(opt.gemeinsame_schnitte(f) for f in folgen),
                                   bewertung=(opt.bewertung(g, len(folgen)) + drehung_text(ohne, len(folgen), gespart)
                                              + arm_text + wende_text),
                                   ohne_drehung=ohne, gehrung_mm=round(gespart, 1) if gespart else None,
                                   gewendet=n_gew or None))
            _beistellung_markieren(g, stangen[s0:] + auswertung[a0:])
            continue
        v = plaene[gewaehlt]
        h = opt.replace(g, stange=gewaehlt, teile=list(g.teile))
        neu, n_gem_gruppe = _variante_stangen(g, v, gewaehlt, positionen, saege, nr)
        stangen += neu
        nr += len(neu)
        n = len(v["stangen"])
        untergrenze = opt.untergrenze(h) if not v["zuschnitt"] else math.ceil(
            (sum(opt.mindestbedarf(g, t) for t in g.teile) + g.endbeschnitt + g.greiferrest - g.ende_bonus) / gewaehlt
            - EPS)
        man = opt.manuell(h) if not v["zuschnitt"] else []
        auswertung.append(dict(profil=g.profil, werkstoff=g.werkstoff, oberflaeche=g.oberflaeche, stange=gewaehlt,
                               grundlaenge=g.stange, teile=len(g.teile), stangen=n, manuell=len(man) if man else n,
                               untergrenze=untergrenze,
                               ausnutzung_manuell=(sum(t.laenge for t in g.teile) / (len(man) * gewaehlt)
                                                   if man else 0),
                               gemeinsam=n_gem_gruppe,
                               bewertung=f"Lieferlänge {m_text(gewaehlt)} m"
                                         + (", optimal (Untergrenze erreicht)"
                                            if not v["zuschnitt"] and n <= untergrenze else "")))
        _beistellung_markieren(g, stangen[s0:] + auswertung[a0:])
    tempo.weiter(uhr, None)
    out = dict(stangen=stangen, auswertung=auswertung, fehler=fehler, neue_profile=neue_profile,
               kennung=_eingabe_kennung(kopf, positionen, k, tabellen, einst))   # neue Eingaben: ohne Merker
    if laengen:
        out["laengen"] = laengen
    return out


# ------------------------------------------------------------------ Schnittplan-Werte
def stangen_werte(ergebnis, kopf, positionen, k, tabellen):
    """Wie _stangen_werte; im Merker je Eingabe einmal gerechnet, jeder Aufrufer bekommt eine eigene Kopie."""
    werte = _gemerkt(("stangen_werte", id(ergebnis), id(kopf), id(positionen), id(k), id(tabellen)),
                     (ergebnis, kopf, positionen, k, tabellen),
                     lambda: _stangen_werte(ergebnis, kopf, positionen, k, tabellen))
    return kopie(werte) if getattr(_MERKER, "werte", None) is not None else werte


def _stangen_werte(ergebnis, kopf, positionen, k, tabellen):
    """Berechnete Spalten je Stange: teile, summe, belegt, rest, ausnutzung, pruefung, gewicht, kosten.
    Stangen mit Musterteilen (eigener Lauf, Patrick 28.10.2026 F4 a) kosten nur den belegten Teil (Endbeschnitt,
    Teile, Schnittverluste) zum Preis der Stange, der Rest geht ins Lager; kosten_voll = Preis der ganzen Stange.
    schrott = Schrotterlös des Verschnitts (Einstellung 'schrott_anteil' in Prozent des Materialpreises, Plan
    „Kalkulation und Berechnung verbessern“ B5): Stangenlänge ohne Teile, ohne den Rest, der ins Lager geht, × Preis
    je mm × Anteil; 0 ohne Einstellung und bei Kundenmaterial."""
    out = []
    # Positionen je Stangengruppe einmal sortieren (lieferstange_preis sucht darin nur die eigene Gruppe; Muster
    # rechnen mit dem Materialpreis der Serie derselben Abmessung)
    nach_gruppe = {}
    for p in positionen:
        nach_gruppe.setdefault(ohne_muster(gruppe_von(p, kopf)), []).append(p)
    preise = {}     # Stangen derselben Gruppe, Länge und Masse kosten dasselbe (lieferstange_preis hängt nur davon ab)
    e = tabellen.get("einstellungen")
    je_zs = _n(einstellung_wert(e, "zuschnitt_kosten")) if neue_preisregeln(e) else 0.0
    saege = _n(einstellung_wert(e, "zuschnitt_verlust"))
    schrott = _n(einstellung_wert(e, "schrott_anteil"))
    reste = (e or {}).get("reste_aktiv") == "ja"
    rest_min = _n(einstellung_wert(e, "rest_min_laenge"))
    for s in ergebnis["stangen"]:
        summe = sum(t["laenge"] for t in s["teile"])
        belegt = s["end"] + summe + s["verlust"]
        max_bis = max((t["bis"] for t in s["teile"]), default=0)
        kgm = kg_je_m(s["profil"], s["werkstoff"], k)
        gewicht = s["stange"] / 1000 * kgm if kgm is not None else None
        ueber = belegt + s["greif"] > s["stange"] + 0.001 or max_bis > s["stange"] - s["greif"] + 0.001
        if s.get("werkstuecke"):        # zugeschnittene Lieferstange: jedes Werkstück für sich
            ueber = belegt + s["greif"] > s["stange"] + 0.001 or any(
                w["laenge"] > _n((maschine(kopf, k) or {}).get("max_stange") or w["laenge"]) + 0.001
                or any(t["bis"] > w["bis"] - w["greif"] + 0.001 or t["von"] < w["von"] + w["end"] - 0.001
                       for t in s["teile"] if t.get("werkstueck") == w["nr"]) for w in s["werkstuecke"])
        out.append(dict(teile=len(s["teile"]), summe=summe, belegt=belegt, rest=s["stange"] - belegt,
                        ausnutzung=summe / s["stange"],
                        pruefung="ÜBERBELEGT" if ueber else "OK",
                        gewicht=gewicht, kosten=None))
        gr = gruppe_der_stange(s)
        schl = (gr, s["stange"], gewicht, bool(s.get("beistellung")))
        if schl not in preise:
            preise[schl] = stangenkosten(s, gewicht, kopf, nach_gruppe.get(ohne_muster(gr), []), k, tabellen)
        # Zuschnitte beim Lieferanten (Patrick 26.10.2026, 1a): Kosten je Zuschnitt wie im Vergleich der Lieferlängen
        zs = zuschnitte(s, saege) if je_zs and not s.get("beistellung") else 0
        out[-1]["kosten"] = preise[schl] + je_zs * zs if preise[schl] is not None else None
        if s.get("muster") and out[-1]["kosten"] is not None:
            out[-1]["kosten_voll"] = out[-1]["kosten"]
            out[-1]["kosten"] *= min(belegt / s["stange"], 1.0) if s["stange"] else 1.0
        if s.get("rest"):       # Reststück aus dem Lager (Nesting C): kalkulatorisch der Restwert, Einkauf 0 €
            out[-1]["kosten"] = _n(s.get("rest_wert"))
            out[-1]["einkauf"] = 0.0
        elif s.get("nesting"):
            out[-1]["einkauf"] = out[-1]["kosten"]
        out[-1]["zuschnitte"] = zs
        out[-1]["schrott"] = 0.0
        if schrott > 0 and out[-1]["kosten"] and s["stange"] and not s.get("beistellung"):
            lager = s["stange"] - belegt if s.get("muster") or reste and s["stange"] - belegt >= rest_min > 0 else 0.0
            je_mm = out[-1].get("kosten_voll", out[-1]["kosten"]) / s["stange"]
            out[-1]["schrott"] = max(0.0, s["stange"] - summe - lager) * je_mm * schrott
    # MAT-013 (Roadmap Phase 2): Mehrstangen bis zur Mindestabnahme des Lieferanten (nur mit Einstellung ja)
    from .material_pruefung import mindest_anwenden
    return mindest_anwenden(out, ergebnis["stangen"], tabellen, e)


def anzeige_stangen(ergebnis, sw=None):
    """Stangen so, wie die Maschine sie lädt (Schnittplan, Stangenbild, Werkstattpapiere): eine vom Lieferanten
    zugeschnittene Lieferstange (z. B. 12 m) erscheint als ihre Werkstücke, jedes wie eine eigene Stange mit
    Endbeschnitt, Teilen und Greiferrest; der Zuschnitt selbst wird nicht gezeigt. Gerechnet wird weiter mit den
    Lieferstangen (ergebnis['stangen']). Ergebnis: [Stange], mit sw = stangen_werte(...) [(Stange, Werte)]; das
    Gewicht einer Lieferstange wird nach Werkstücklänge auf ihre Werkstücke verteilt, die Kosten aller
    zugeschnittenen Lieferstangen einer Gruppe nach Länge auf alle Werkstücke der Gruppe (Abfall gleichmäßig,
    auch wenn eine Lieferstange nur ein Werkstück trägt)."""
    stangen = (ergebnis or {}).get("stangen", [])
    mit_werten = sw is not None
    sw = sw if mit_werten else [None] * len(stangen)
    topf = {}                           # Gruppe -> [Kosten der Lieferstangen, Länge der Werkstücke]
    for s, w in zip(stangen, sw):
        if s.get("werkstuecke") and w is not None and w["kosten"] is not None:
            t = topf.setdefault((gruppe_der_stange(s), s["stange"]), [0.0, 0.0])
            t[0] += w["kosten"]
            t[1] += sum(x["laenge"] for x in s["werkstuecke"])
    out = []
    for s, w in zip(stangen, sw):
        if not s.get("werkstuecke"):
            out.append((dict(s, nr=len(out) + 1), w))
            continue
        kosten_t, laenge_t = topf.get((gruppe_der_stange(s), s["stange"]), (0.0, 0.0))
        belegung = dict(b.split(": ", 1) for b in s.get("belegung", "").split(" || ") if ": " in b)
        for x in s["werkstuecke"]:
            teile = [dict({n: v for n, v in t.items() if n != "werkstueck"}, von=round(t["von"] - x["von"], 2),
                          bis=round(t["bis"] - x["von"], 2)) for t in s["teile"] if t.get("werkstueck") == x["nr"]]
            summe = sum(t["laenge"] for t in teile)
            verlust = round(x["laenge"] - x["end"] - summe - x["greif"], 2)     # Trennschnitte und Aufrundung
            st = dict(nr=len(out) + 1, profil=s["profil"], werkstoff=s["werkstoff"], oberflaeche=s.get("oberflaeche"),
                      stange=x["laenge"], grundlaenge=s.get("grundlaenge"), end=x["end"], greif=x["greif"], greif_3d=x.get("greif_3d", False),
                      verlust=verlust, trennungen=len(teile), gemeinsam=sum(1 for t in teile if t.get("eingespart_mm")),
                      belegung=belegung.get(f"W{x['nr']} {mm_text(x['laenge'])}", ""), teile=teile, zugeschnitten=True)
            if s.get("beistellung"):
                st["beistellung"] = s["beistellung"]
            wx = None
            if mit_werten:
                anteil = x["laenge"] / laenge_t if laenge_t else 0
                belegt = x["end"] + summe + verlust
                wx = dict(teile=len(teile), summe=summe, belegt=belegt, rest=x["laenge"] - belegt,
                          ausnutzung=summe / x["laenge"], pruefung=w["pruefung"],
                          gewicht=w["gewicht"] * x["laenge"] / s["stange"] if w["gewicht"] is not None else None,
                          kosten=kosten_t * anteil if w["kosten"] is not None else None)
            out.append((st, wx))
    return out if mit_werten else [s for s, _ in out]


def zuschnitte(s, saege):
    """Zuschnitte des Lieferanten an einer Lieferstange: zwischen den Werkstücken und vor dem Rest, wenn ein Rest
    bleibt (wie variante_kennzahlen); 0 bei einer nicht zugeschnittenen Stange."""
    ws = s.get("werkstuecke") or []
    if not ws:
        return 0
    return len(ws) - 1 + (1 if s["stange"] - ws[-1]["bis"] > saege + EPS else 0)


def stangenkosten(s, gewicht, kopf, positionen, k, tabellen):
    """Materialkosten einer Stange (lieferstange_preis); Kundenmaterial kostet nichts."""
    if s.get("beistellung"):
        return 0.0
    return lieferstange_preis(gruppe_der_stange(s), s["stange"], gewicht, kopf, positionen, k, tabellen)[0]


def oberflaeche_aufpreis_m(ob, profil, werkstoff, k):
    """Aufpreis der Oberfläche in € je m Stange: 'Aufpreis je' €/m (leer, wie bisher), €/kg × Metergewicht oder
    €/m² × Umfang (Plan Abrechnungsregeln 28.10.2026). Ohne Gewicht bzw. Umfang 0."""
    z = k.oberflaechen.get(ob or "") or {}
    w = _n(z.get("aufpreis_m"))
    basis = z.get("aufpreis_basis") or "€/m"
    if not w or basis == "€/m":
        return w
    if basis == "€/kg":
        return w * _n(kg_je_m(profil, werkstoff, k))
    pr = k.profile.get(profil)
    if not pr or pr.get("a") is None:
        return 0.0
    u = opt.umfang(pr.get("form"), pr["a"], pr.get("b"), pr.get("wand"), flaeche_wirksam(pr), profil,
                   profil_im_angebot(pr, None, profil, werkstoff, k).get("r_aussen"), wand_flansch=pr.get("wand_max"))
    return w * _n(u) / 1000


def haendler_mehrlaenge(laenge, einst=None, tabellen=None):
    """Länge, die der Händler je Stange zusätzlich berechnet (nur Preis, nicht Planung): Einstellungen
    'haendler_mehr_kurz' bis zur Grenze 'haendler_mehr_grenze' (Vorgabe 50 mm bis 6.500 mm), darüber
    'haendler_mehr_lang' (Vorgabe 100 mm, z. B. 12 m). Einstellungen aus einst, sonst aus tabellen['einstellungen']."""
    e = einst if einst is not None else (tabellen or {}).get("einstellungen")
    lang = laenge > _n(einstellung_wert(e, "haendler_mehr_grenze")) + EPS
    return _n(einstellung_wert(e, "haendler_mehr_lang" if lang else "haendler_mehr_kurz"))


def lieferstange_preis(gr, laenge, gewicht, kopf, positionen, k, tabellen, einst=None, mehr=True):
    """Wie _lieferstange_preis (im Merker je Eingabe einmal gerechnet)."""
    return _gemerkt(("lieferstange_preis", gr, laenge, gewicht, id(kopf), id(positionen), id(k), id(tabellen),
                     id(einst), mehr), (kopf, positionen, k, tabellen, einst),
                    lambda: _lieferstange_preis(gr, laenge, gewicht, kopf, positionen, k, tabellen, einst, mehr))


def _lieferstange_preis(gr, laenge, gewicht, kopf, positionen, k, tabellen, einst=None, mehr=True):
    """Materialkosten einer Stange der Länge laenge für die Gruppe gr (Profil, Werkstoff, Oberfläche, Stangenlänge
    des Angebots): Preis €/m im Angebot > ERP-Preis des Angebots (erp_preis) > Zeile in 'Lieferlängen' mit dieser
    Länge und Preis > 'Preise' >
    Tonnenpreis; zu den drei letzten kommt der Aufpreis der Oberfläche je m. Nach Länge oder Gewicht berechnete
    Preise gelten für die Länge + Händler-Mehrlänge (mehr=False: ohne, für den €/m). Ergebnis (€, fehlt): fehlt = Text,
    wenn der Preis nicht belastbar ist (kein Preis; Lieferlänge ohne eigenen Preis bei 'Preise' in €/Stange einer
    anderen Länge), sonst None."""
    profil, werkstoff, ob = gr[:3]
    # berechnete Länge (Händler-Mehrlänge) für Preise nach Länge oder Gewicht; €/Stange bleibt je Stange
    lb = laenge + (haendler_mehrlaenge(laenge, einst, tabellen) if mehr and laenge else 0)
    gb = gewicht * lb / laenge if gewicht is not None and laenge else gewicht
    ab = [p["preis_m"] for p in positionen if _n(p.get("preis_m")) and ohne_muster(gruppe_von(p, kopf)) == ohne_muster(gr)]
    if ab and max(ab) > 0:
        return max(ab) * lb / 1000, None
    e = erp_preis(kopf, gr)
    if e is not None:          # ERP-Einkaufspreis des Angebots (erp_preise.py): echter €/m, ohne Aufpreis und Teuerung
        return e["preis"] * lb / 1000, None
    aufpreis_m = oberflaeche_aufpreis_m(ob, profil, werkstoff, k)
    aufpreis = aufpreis_m * lb / 1000

    def mit_teuerung(material, auf, fehlt):
        """Material + Teuerungszuschlag des Werkstoffs + Aufpreis der Oberfläche (der Zuschlag nicht auf den Aufpreis)."""
        zuschlag, f = teuerung_betrag(material, gb, werkstoff, k)
        return material + zuschlag + auf, fehlt or f

    zl = next((z for z in lieferlaengen(profil, werkstoff, k, tabellen, einst) if z["laenge"] == laenge), None)
    if zl is not None and zl.get("basis"):
        if zl["basis"] == "€/kg":
            return mit_teuerung(_n(gb) * zl["preis"], aufpreis, None if gewicht is not None else "Gewicht fehlt")
        if zl["basis"] == "€/m":
            return mit_teuerung(zl["preis"] * lb / 1000, aufpreis, None)
        return mit_teuerung(zl["preis"], aufpreis_m * laenge / 1000, None)
    z = preis_zeile(profil, werkstoff, k, tabellen)
    if z is not None:
        if z["basis"] == "€/kg":
            return mit_teuerung(_n(gb) * z["preis"], aufpreis, None if gewicht is not None else "Gewicht fehlt")
        if z["basis"] == "€/m":
            return mit_teuerung(z["preis"] * lb / 1000, aufpreis, None)
        if z["basis"] == "€/Stange":
            fehlt = (f"Preis für {mm_text(laenge)} mm fehlt (Lieferlängen)"
                     if zl is not None and z["lieferlaenge"] != laenge else None)
            return mit_teuerung(z["preis"] * laenge / z["lieferlaenge"], aufpreis_m * laenge / 1000, fehlt)
    tonne = (k.werkstoffe.get(werkstoff) or {}).get("tonnenpreis")
    return mit_teuerung(_n(gb) * _n(tonne) / 1000, aufpreis, None if _n(tonne) > 0 and gewicht is not None
                        else f"kein Materialpreis für {profil} / {werkstoff}")


def erp_schluessel(profil, werkstoff, oberflaeche):
    return f"{profil}|{werkstoff}|{oberflaeche or ''}"


def erp_preis(kopf, gr, vorschlag=False):
    """ERP-Einkaufspreis, den das Angebot nach dem Optimieren für Profil + Werkstoff + Oberfläche gewählt hat (Plan
    ERP-Preise 30.10.2026: Vorschlag nach Bedarf, angebote.erp_preise): dict(preis €/m, datum, menge, stangen,
    artikelnr, bemerkung) oder None (dann wie bisher Lieferlängen/Preise/Tonnenpreis). Nie bei Kundenmaterial.
    Seit 23.11.2026 (Patrick) wird nur ein Kauf direkt eingesetzt, der jung genug ist und zur Stangenzahl passt
    (direkt=True, erp_preise.angebot_vorschlag); die anderen sind nur Vorschlag (vorschlag=True liefert sie).
    Ältere Angebote ohne das Feld rechnen wie bisher."""
    z = _erp_eintrag(kopf, gr)
    if z is None:
        return None
    return z if bool(z.get("direkt", True)) != vorschlag else None


def _erp_eintrag(kopf, gr):
    e = (kopf or {}).get("erp_preise")
    if not e or "Kunde" in tuple(gr[4:]):
        return None
    if isinstance(e, str):
        import json
        e = json.loads(e)
    z = e.get(erp_schluessel(gr[0], gr[1], gr[2]))
    return z if z and _n(z.get("preis")) > 0 else None


def teuerung(werkstoff_id, k, zeile=None):
    """Teuerungszuschlag des Werkstoffs (Plan 29.10.2026 1a): (Art, Wert, Stand) mit Art '%' oder '€/kg', sonst None
    (keine Art, Wert leer oder 0). zeile = Werkstoffzeile statt Suche in k."""
    w = zeile if zeile is not None else werkstoff_zeile(werkstoff_id, k)
    art, wert = w.get("teuerung_art"), w.get("teuerung_wert")
    if art not in TEUERUNG_ARTEN or not isinstance(wert, (int, float)) or isinstance(wert, bool) or not wert:
        return None
    return art, float(wert), w.get("teuerung_stand") or None


def teuerung_betrag(material, gewicht, werkstoff_id, k):
    """Teuerungszuschlag in € auf den Materialpreis material (ohne Oberflächen-Aufpreis) einer Stange mit dem
    berechneten Gewicht gewicht: (€, fehlt). '%' = Anteil von material, '€/kg' = Gewicht × Wert; fehlt = 'Gewicht
    fehlt', wenn der Zuschlag je kg gilt und das Gewicht fehlt. Ohne Zuschlag (0, None)."""
    t = teuerung(werkstoff_id, k)
    if t is None:
        return 0.0, None
    art, wert, _ = t
    if art == TEUERUNG_PROZENT:
        return material * wert / 100, None
    if gewicht is None:
        return 0.0, "Gewicht fehlt"
    return gewicht * wert, None


TEUERUNG_ALT_MONATE = 3   # älter: Hinweis im Angebots-Check (Zuschläge ändern sich meist monatlich)


def teuerung_hinweise(positionen, k, heute=None):
    """Hinweise für den Angebots-Check wie laser_hinweise: [dict(werkstoff, text, zeilen)] für Werkstoffe aktiver
    Rohrlaser-Positionen, deren Teuerungszuschlag ohne Stand oder älter als TEUERUNG_ALT_MONATE ist."""
    import datetime
    out = {}
    for i, p in enumerate(positionen or ()):
        if not position_aktiv(p) or kein_laserteil(p) or beigestellt(p):
            continue
        t = teuerung(p.get("werkstoff_id"), k)
        if t is None:
            continue
        try:
            alt = ((heute or datetime.date.today()) - datetime.date.fromisoformat(str(t[2]))).days / 30.4
        except ValueError:
            alt = None
        if alt is not None and alt <= TEUERUNG_ALT_MONATE:
            continue
        grund = "ohne Stand" if alt is None else f"älter als {TEUERUNG_ALT_MONATE} Monate"
        out.setdefault(p["werkstoff_id"], dict(werkstoff=p["werkstoff_id"], zeilen=[],
                                               text=f"{teuerung_text(p['werkstoff_id'], k)} {grund}, bitte prüfen")
                       )["zeilen"].append(i)
    return list(out.values())


def teuerung_text(werkstoff_id, k):
    """Teuerungszuschlag als Text, z. B. 'Teuerungszuschlag 8 % (Stand 01.10.2026)', sonst None."""
    import datetime
    t = teuerung(werkstoff_id, k)
    if t is None:
        return None
    art, wert, stand = t
    text = f"Teuerungszuschlag {zahl(wert)} {art}" if art == TEUERUNG_PROZENT else f"Teuerungszuschlag {zahl(wert)} €/kg"
    try:
        text += f" (Stand {datetime.date.fromisoformat(str(stand)).strftime('%d.%m.%Y')})"
    except ValueError:
        pass
    return text


def meterpreis(p, kopf, positionen, k, tabellen):
    """Materialpreis €/m einer Position für die Anzeige im Angebot: (berechnet, wirksam, fehlt). berechnet = aus
    Lieferlängen/Preise/Tonnenpreis + Aufpreis der Oberfläche für die wirksame Stangenlänge (ohne Preise von Hand),
    wirksam = womit die Stangen der Gruppe rechnen (höchster Preis von Hand einer Position der Gruppe, sonst
    berechnet). None ohne Profil, Werkstoff oder Stangenlänge und bei Zukaufteilen."""
    if kein_laserteil(p) or beigestellt(p) or _leer(p.get("profil_id")) or _leer(p.get("werkstoff_id")):
        return None, None, None
    gr = gruppe_von(p, kopf)
    laenge = gr[3]
    if not laenge or laenge <= 0:
        return None, None, None
    kgm = kg_je_m(p["profil_id"], p["werkstoff_id"], k)
    gewicht = laenge / 1000 * kgm if kgm is not None else None
    preis, fehlt = lieferstange_preis(gr, laenge, gewicht, kopf, [], k, tabellen, mehr=False)
    # 'Preis für … fehlt': €/Stange einer anderen Länge anteilig umgerechnet, als Richtwert anzeigen
    berechnet = preis * 1000 / laenge if preis > 0 and (fehlt is None or fehlt.startswith("Preis für")) else None
    wirksam = lieferstange_preis(gr, laenge, gewicht, kopf, positionen, k, tabellen, mehr=False)[0] * 1000 / laenge
    return berechnet, (wirksam if wirksam > 0 else None), fehlt


def material_abmessungen(kopf, positionen, ergebnis, k, tabellen):
    """Materialeinsatz und Meterpreis je Abmessung (Stangengruppe: Profil, Werkstoff, Oberfläche, Stangenlänge, ggf.
    Kundenmaterial) für den Dialog 'Meterpreise' und das Kalkulation-PDF, in der Reihenfolge der Positionen.
    Je Gruppe dict(gruppe, profil, werkstoff, oberflaeche, stange, kunde, positionen [Pos.-Nr.], ids, teile_m
    (Teilelängen × Rohrstücke [m]), berechnet, wirksam, fehlt (wie meterpreis), manuell (Preis von Hand €/m oder None),
    kg_m, erp (ERP-Preis des Angebots, erp_preis)) und aus dem Schnittplan (ergebnis, sonst 0): stangen, laengen {Lieferlänge: Anzahl}, meter, kg, kosten,
    nutz_m (eingeplante Teile [m]), ausnutzung (None ohne Stangen)."""
    out = {}
    for p in positionen:
        if kein_laserteil(p) or _leer(p.get("profil_id")) or _leer(p.get("werkstoff_id")):
            continue
        gr = gruppe_von(p, kopf)
        g = out.get(gr)
        if g is None:
            berechnet, wirksam, fehlt = meterpreis(p, kopf, positionen, k, tabellen)
            hand = [p2["preis_m"] for p2 in positionen if _n(p2.get("preis_m")) > 0 and not kein_laserteil(p2)
                    and gruppe_von(p2, kopf) == gr]
            g = out[gr] = dict(gruppe=gr, profil=gr[0], werkstoff=gr[1], oberflaeche=gr[2], stange=gr[3],
                               kunde=beigestellt(p), positionen=[], ids=[], teile_m=0.0, berechnet=berechnet,
                               wirksam=wirksam, fehlt=fehlt, manuell=max(hand) if hand else None,
                               kg_m=kg_je_m(gr[0], gr[1], k), erp=erp_preis(kopf, gr), stangen=0, laengen={}, meter=0.0, kg=0.0, kosten=0.0,
                               nutz_m=0.0, ausnutzung=None)
        g["positionen"].append(p.get("pos"))
        g["ids"].append(p.get("id"))
        g["teile_m"] += _n(p.get("laenge")) * rohrstuecke(p) / 1000      # Halbschalen: Rohrstücke
    if ergebnis and ergebnis.get("stangen"):
        for s, w in zip(ergebnis["stangen"], stangen_werte(ergebnis, kopf, positionen, k, tabellen)):
            gr = gruppe_einheitlich(gruppe_der_stange(s))
            g = out.get(gr)
            if g is None:
                continue
            g["stangen"] += 1
            g["laengen"][s["stange"]] = g["laengen"].get(s["stange"], 0) + 1
            g["meter"] += s["stange"] / 1000
            g["kg"] += _n(w["gewicht"])
            g["kosten"] += _n(w["kosten"])
            g["nutz_m"] += w["summe"] / 1000
        for g in out.values():
            g["ausnutzung"] = g["nutz_m"] / g["meter"] if g["meter"] else None
    return list(out.values())


PREIS_ALT_MONATE = 6      # älter: Hinweis im Tooltip des Meterpreises


def preis_herkunft(p, kopf, k, tabellen, heute=None):
    """Woher der berechnete Meterpreis kommt, als Text für den Tooltip (Prüfbericht C-3): Zeile aus 'Lieferlängen'
    oder 'Preise' mit Preis, Gültig ab und Lieferant, sonst der Tonnenpreis des Werkstoffs; ist der Preis älter als
    PREIS_ALT_MONATE, steht ein Hinweis dabei; ein Teuerungszuschlag des Werkstoffs steht dahinter. None ohne Profil,
    Werkstoff oder bei Zukaufteilen."""
    if kein_laserteil(p) or _leer(p.get("profil_id")) or _leer(p.get("werkstoff_id")):
        return None
    e = erp_preis(kopf, gruppe_von(p, kopf))
    if e is not None:
        return f"Herkunft: {e.get('bemerkung') or 'ERP-Preis'}"
    pid, wid, laenge = p["profil_id"], p["werkstoff_id"], gruppe_von(p, kopf)[3]
    text = _preis_herkunft_text(pid, wid, laenge, k, tabellen, heute)
    tz = teuerung_text(wid, k)
    return f"{text}, zzgl. {tz}" if tz and text != "Herkunft: kein Preis hinterlegt" else text


def _preis_herkunft_text(pid, wid, laenge, k, tabellen, heute):
    import datetime
    z = next((r for r in lieferlaengen(pid, wid, k, tabellen, auto=False) if _n(r.get("laenge")) == _n(laenge)), None)
    quelle = "Lieferlängen"
    if z is None:
        z, quelle = preis_zeile(pid, wid, k, tabellen), "Preise"
    if z is None or _leer(z.get("basis")):
        t = (k.werkstoffe.get(wid) or {}).get("tonnenpreis")
        return f"Herkunft: Tonnenpreis {wid} {zahl(_n(t))} €/t (Werkstoffe)" if t else "Herkunft: kein Preis hinterlegt"
    text = f"Herkunft: {quelle} {zahl(_n(z.get('preis')))} {z.get('basis')}"
    if z.get("lieferant"):
        text += f", Lieferant {z['lieferant']}"
    try:
        ab = datetime.date.fromisoformat(str(z.get("gueltig_ab") or ""))
    except ValueError:
        return text + ", ohne Datum"
    text += f", gültig ab {ab.strftime('%d.%m.%Y')}"
    monate = ((heute or datetime.date.today()) - ab).days / 30.4
    if monate > PREIS_ALT_MONATE:
        text += f" – Achtung: über {PREIS_ALT_MONATE} Monate alt, Preis prüfen"
    return text


# ------------------------------------------------------------------ Lieferlängen (z. B. 6 m gegen 12 m)
# Je Gruppe (Profil + Werkstoff + Oberfläche + Stangenlänge des Angebots) werden die weiteren Lieferlängen aus den
# Stammdaten 'Lieferlängen' unter gleichen Bedingungen geplant (gleiche Teile, Endbeschnitt, Greiferrest,
# Schnittverlust) und mit der Stangenlänge des Angebots verglichen. Längen über der max. Stangenlänge der Maschine
# schneidet der Lieferant in Werkstücke (optimierung.zuschnitt); kein Werkstück ist länger als die Maschine laden
# kann. Reste sind Verschnitt, es entsteht kein Bestand.
LAENGE_STANDARD, LAENGE_ALTERNATIVE, LAENGE_KEIN_VORTEIL, LAENGE_ANGABEN_FEHLEN, LAENGE_NUR_ALTERNATIVE = (
    "standard", "alternative", "kein_vorteil", "angaben_fehlen", "nur_alternative")


def mm_text(w):
    from .stammdaten import zahl_als_text
    return zahl_als_text(w, 0)


def m_text(laenge):
    """12000 -> '12', 6500 -> '6,5'."""
    return zahl(laenge / 1000, 2)


def einstellung_wert(einst, name):
    """Wert einer Einstellung, fehlt sie (Tests, ältere Aufrufe), die Vorgabe."""
    from .stammdaten import EINSTELLUNG
    w = (einst or {}).get(name)
    return w if isinstance(w, (int, float)) and not isinstance(w, bool) else EINSTELLUNG[name].vorgabe


def laengen_schluessel(gr):
    """Schlüssel einer Gruppe (Profil, Werkstoff, Oberfläche, Stangenlänge[, Beistellung]) für die gespeicherte
    Längenwahl."""
    profil, werkstoff, ob, stange = gr[:4]
    mu = len(gr) > 4 and gr[-1] == MUSTER          # Muster: eigener Lauf, eigene Stangenvorgabe
    bs = gr[4] if len(gr) > 4 + mu and gr[4] else ""
    return f"{profil}|{werkstoff}|{ob or ''}|{int(stange) if float(stange).is_integer() else stange}" + \
        (f"|{bs}" if bs else "") + (f"|{MUSTER}" if mu else "")


def lieferlaengen(profil_id, werkstoff_id, k, tabellen, einst=None, auto=True):
    """Gültige Zeilen aus 'Lieferlängen' (Prüfung OK) für Profil + Werkstoff, nach Länge. Ohne Zeile (auto): Profile
    mit Hüllkreis-Ø über der Einstellung laenge_auto_huellkreis (Vorgabe 70 mm, 0 = aus) gelten als in
    laenge_auto (Vorgabe 12.000 mm) lieferbar, Preis wie 'Preise' (Zeile mit automatisch=True)."""
    from .stammdaten import LIEFERLAENGEN, pruefen
    zeilen = [z for z in (tabellen or {}).get("lieferlaengen") or []
              if z.get("profil_id") == profil_id and z.get("werkstoff_id") == werkstoff_id
              and pruefen(LIEFERLAENGEN, z, k) == "OK"]
    if zeilen or not auto:
        return sorted(zeilen, key=lambda z: z["laenge"])
    grenze, laenge = _n(einstellung_wert(einst, "laenge_auto_huellkreis")), _n(einstellung_wert(einst, "laenge_auto"))
    pr = k.profile.get(profil_id)
    hk = huellkreis(pr) if pr else None
    if grenze > 0 and laenge > 0 and hk is not None and hk > grenze + EPS:
        return [dict(profil_id=profil_id, werkstoff_id=werkstoff_id, laenge=laenge, basis=None, preis=None,
                     automatisch=True)]
    return []


def laengen_der_gruppe(g, k, tabellen, einst=None):
    """Lieferbare Längen einer Gruppe: dict(ausgenommen, zeilen, alternativen=[Längen ≠ Stangenlänge des Angebots],
    basis_lieferbar). Ohne Zeilen in 'Lieferlängen' gilt wie bisher nur die Stangenlänge des Angebots, außer bei
    Profilen über dem Hüllkreis-Ø der Einstellung (dann zusätzlich 12 m, lieferlaengen); mit 'Lieferlängen
    vergleichen = nein' am Profil nur die Stangenlänge des Angebots (ausgenommen). Gibt es eigene Zeilen, ist die
    Stangenlänge des Angebots nur lieferbar, wenn sie dort oder als Liefer-Stangenlänge in 'Preise' steht. Ist der
    Vergleich in den Einstellungen aus (laengen_vergleichen) und die Stangenlänge des Angebots lieferbar, wie ohne
    Zeilen."""
    zeilen = lieferlaengen(g.profil, g.werkstoff, k, tabellen, einst)
    if ((k.profile.get(g.profil) or {}).get("laengenvergleich") or "").strip().lower() == "nein":
        return dict(ausgenommen=True, zeilen=zeilen, alternativen=[], basis_lieferbar=True)
    if not zeilen:
        return dict(ausgenommen=False, zeilen=[], alternativen=[], basis_lieferbar=True)
    z = preis_zeile(g.profil, g.werkstoff, k, tabellen) if tabellen and "preise" in tabellen else None
    lieferbar = {r["laenge"] for r in zeilen} | ({z["lieferlaenge"]} if z and z.get("lieferlaenge") else set())
    basis = g.stange in lieferbar or all(r.get("automatisch") for r in zeilen)
    if basis and not laengen_vergleichen(einst):
        return dict(ausgenommen=False, zeilen=[], alternativen=[], basis_lieferbar=True)
    return dict(ausgenommen=False, zeilen=zeilen, alternativen=sorted({r["laenge"] for r in zeilen} - {g.stange}),
                basis_lieferbar=basis)


def laenge_automatisch(einst):
    """Einstellung 'laenge_automatisch': die empfohlene Lieferlänge beim Optimieren selbst wählen (Vorgabe ja). Ohne
    Einstellungen (Tests, ältere Aufrufe) wie bisher nein. Wirkt nur mit Vergleich der Lieferlängen."""
    if einst is None:
        return False
    return (einst.get("laenge_automatisch") or "ja") == "ja"


def laengen_vergleichen(einst):
    """Einstellung 'laenge_vergleich': andere Lieferlängen beim Optimieren vergleichen (Vorgabe nein). Ohne
    Einstellungen (Tests, ältere Aufrufe ohne einst) wie bisher ja."""
    if einst is None:
        return True
    return (einst.get("laenge_vergleich") or "nein") == "ja"


def variante_gruppe(g, laenge, m):
    """Gruppe mit Lieferlänge laenge ohne Zuschnitt, wie variante_planen sie optimiert; None, wenn zugeschnitten
    wird oder ein Teil nicht auf die Stange passt."""
    maxw = _n((m or {}).get("max_stange"))
    if maxw and laenge > maxw + EPS:
        return None
    h = opt.replace(g, stange=laenge, teile=list(g.teile))
    if any(h.endbeschnitt + t.laenge + h.kerf > h.stange - max(h.greiferrest - h.ende_bonus * t.ende_frei, t.rest) + EPS
           for t in h.teile):
        return None
    return h


def variante_planen(g, laenge, m, saege, puffer=0):
    """Planung einer Gruppe mit Lieferlänge laenge. Ergebnis dict(laenge, zuschnitt, stangen, fehler):
    stangen = je Lieferstange [(Werkstücklänge, Folge)] (ohne Zuschnitt ein Werkstück = die ganze Stange),
    fehler = Text, wenn die Planung nicht ausführbar ist."""
    maxw = _n((m or {}).get("max_stange"))
    out = dict(laenge=laenge, zuschnitt=bool(maxw and laenge > maxw + EPS), stangen=[], fehler=None)
    if not out["zuschnitt"]:
        h = variante_gruppe(g, laenge, m)
        if h is None:
            out["fehler"] = "Teil länger als Nutzlänge der Stange"
            return out
        folgen = opt.optimiere(h)
        opt.pruefe([h], [folgen])
        out["stangen"] = [[(laenge, f)] for f in folgen]
        return out
    minw = min(_n((m or {}).get("min_stange")), maxw)
    st = opt.zuschnitt(g, laenge, maxw, saege, minw, puffer)
    if st is None:
        out["fehler"] = f"Teil passt in kein Werkstück bis {mm_text(maxw)} mm"
        return out
    opt.pruefe_zuschnitt(g, st, laenge, maxw, saege, minw)
    out["stangen"] = st
    return out


MISCHEN_MAX = 3          # so viele am schlechtesten belegte lange Lieferstangen werden höchstens ersetzt


def mischung_planen(g, v, saege, maxk=MISCHEN_MAX, plan=False):
    """Vorschlag 'Mischen' (Patrick 28.10.2026, zunächst nur zum Ansehen): die am schlechtesten belegten
    Lieferstangen einer längeren Variante v (variante_planen) durch Stangen der Stangenlänge des Angebots ersetzen,
    z. B. 10 × 12 m + 1 × 6 m statt 11 × 12 m. Probiert 1 … maxk Stangen, es gilt die mit der größten
    Materialersparnis. Ergebnis dict(lang, basis, werkstuecke, zuschnitte, material_mm, verschnitt_mm, gemeinsam)
    oder None, wenn Mischen kein Material spart oder ein betroffenes Teil nicht auf die Stange passt. plan=True:
    zusätzlich 'plan' = (verbleibende lange Lieferstangen, Folgen der Stangen in der Stangenlänge des Angebots)."""
    laenge, basis = v["laenge"], g.stange
    if v["fehler"] or not v["stangen"] or laenge <= basis + EPS:
        return None

    def teile_von(st):
        return [t for _, f in st for t, _ in f]

    def schnitte(st):
        return (len(st) - 1 + (1 if laenge - opt.zuschnitt_belegt([l for l, _ in st], saege) > saege + EPS else 0)
                if v["zuschnitt"] else 0)
    reihe = sorted(v["stangen"], key=lambda st: sum(t.laenge for t in teile_von(st)))
    beste = None
    for k in range(1, min(maxk, len(reihe)) + 1):
        weg = reihe[:k]
        h = opt.replace(g, teile=[t for st in weg for t in teile_von(st)])
        if variante_gruppe(h, basis, None) is None:
            break
        folgen = opt.optimiere(h)
        opt.pruefe([h], [folgen])
        gespart = k * laenge - len(folgen) * basis
        if gespart > EPS and (beste is None or gespart > beste[0] + EPS):
            beste = (gespart, k, weg, folgen)
    if beste is None:
        return None
    _, k, weg, folgen = beste
    n = len(v["stangen"])
    nutz = sum(t.laenge for t in g.teile)
    material = (n - k) * laenge + len(folgen) * basis
    if plan:
        return dict(plan=([st for st in v["stangen"] if not any(st is w for w in weg)], folgen))
    return dict(lang=n - k, basis=len(folgen), basis_laenge=basis,
                werkstuecke=sum(len(st) for st in v["stangen"]) - sum(len(st) for st in weg) + len(folgen),
                zuschnitte=sum(schnitte(st) for st in v["stangen"]) - sum(schnitte(st) for st in weg),
                material_mm=material, verschnitt_mm=material - nutz,
                gemeinsam=sum(opt.gemeinsame_schnitte(f) for st in v["stangen"] if not any(st is w for w in weg)
                              for _, f in st) + sum(opt.gemeinsame_schnitte(f) for f in folgen))


def mischung_stangen(kopf, positionen, k, tabellen, einst, vg, laenge):
    """Stangen (wie optimieren['stangen']) des Vorschlags Mischen der Gruppe vg (Eintrag aus ergebnis['laengen'])
    mit Lieferlänge laenge, nur zum Ansehen (Stangenbild); [] wenn es den Vorschlag nicht mehr gibt."""
    gruppen, _, _ = gruppen_bilden(kopf, positionen, k, tabellen, einst)
    g = next((g for g in gruppen if laengen_schluessel(gruppe_schluessel(g)) == vg["schluessel"]), None)
    m = maschine(kopf, k)
    if g is None or m is None:
        return []
    saege = _n(einstellung_wert(einst, "zuschnitt_verlust"))
    v = variante_planen(g, laenge, m, saege, _n(einstellung_wert(einst, "zuschnitt_puffer")))
    mi = mischung_planen(g, v, saege, plan=True)
    if not mi:
        return []
    lang, folgen = mi["plan"]
    v2 = dict(v, stangen=lang + [[(g.stange, f)] for f in folgen])
    stangen, _ = _variante_stangen(g, v2, laenge, positionen, saege, 0,
                                   [laenge] * len(lang) + [g.stange] * len(folgen))
    return stangen


def mischung_text(m, laenge):
    """'10 × 12 m + 1 × 6 m'"""
    return f"{m['lang']} × {m_text(laenge)} m + {m['basis']} × {m_text(m['basis_laenge'])} m"


def variante_kennzahlen(g, v, saege):
    """Kennzahlen einer geplanten Variante (zum Speichern im Ergebnis, ohne Kosten)."""
    nutz = sum(t.laenge for t in g.teile)
    n = len(v["stangen"])
    folgen = [f for s in v["stangen"] for _, f in s]
    zuschnitte = sum(len(s) - 1 + (1 if v["laenge"] - opt.zuschnitt_belegt([l for l, _ in s], saege) > saege + EPS
                                   else 0) for s in v["stangen"]) if v["zuschnitt"] else 0
    reste = []                  # was je Werkstück hinter dem letzten Schnitt bleibt (+ ungenutztes Zuschnittstück)
    for st in v["stangen"]:
        for laenge, f in st:
            reste.append(round(laenge - opt.verbrauch(opt.replace(g, stange=laenge, teile=[]), f), 1))
        if v["zuschnitt"]:
            frei = v["laenge"] - opt.zuschnitt_belegt([laenge for laenge, _ in st], saege) - saege
            if frei > EPS:
                reste.append(round(frei, 1))
    return dict(laenge=v["laenge"], zuschnitt=v["zuschnitt"], fehler=v["fehler"], lieferstangen=n, reste_mm=reste,
                werkstuecke=len(folgen), zuschnitte=zuschnitte, material_mm=n * v["laenge"], nutz_mm=nutz,
                verschnitt_mm=n * v["laenge"] - nutz if n else 0, gemeinsam=sum(opt.gemeinsame_schnitte(f) for f in folgen),
                werkstueck_laengen=sorted({l for s in v["stangen"] for l, _ in s}, reverse=True) if v["zuschnitt"]
                else [])


def laengen_vergleich_gruppe(g, k, tabellen, m, saege, basis_plan=None, einst=None, info=None):
    """Vergleichsdaten einer Gruppe (ohne Kosten) oder None, wenn es für sie keine Lieferlängen gibt.
    basis_plan: schon gerechnete Folgen mit der Stangenlänge des Angebots (spart eine Optimierung).
    Ergebnis dict(schluessel, profil, werkstoff, oberflaeche, stange, ausgenommen, basis_lieferbar,
    varianten=[Kennzahlen, die erste ist die Stangenlänge des Angebots, falls lieferbar]) und die Pläne
    (Länge -> variante_planen) für die Übernahme. info: schon ermittelte laengen_info."""
    info = info if info is not None else laengen_info(g, k, tabellen, m, einst)
    if not info["zeilen"] and not info["ausgenommen"]:
        return None, {}
    puffer = _n(einstellung_wert(einst, "zuschnitt_puffer"))
    plaene = {}
    if info["basis_lieferbar"]:
        plaene[g.stange] = (dict(laenge=g.stange, zuschnitt=False, stangen=[[(g.stange, f)] for f in basis_plan],
                                 fehler=None) if basis_plan is not None else variante_planen(g, g.stange, m, saege,
                                                                                             puffer))
    for laenge in info["alternativen"]:
        plaene[laenge] = variante_planen(g, laenge, m, saege, puffer)
    gr = (g.profil, g.werkstoff, g.oberflaeche, g.stange, g.beistellung)
    kennzahlen = []
    for laenge, v in plaene.items():
        kz = variante_kennzahlen(g, v, saege)
        # Vorschlag Mischen nur mit eingeschaltetem Vergleich (Patrick 28.10.2026) und wenn die Stangenlänge des
        # Angebots bestellt werden kann
        if laenge != g.stange and laengen_vergleichen(einst) and info.get("basis_bestellbar", info["basis_lieferbar"]) \
                and not info["ausgenommen"]:
            mi = mischung_planen(g, v, saege)
            if mi:
                kz["mischung"] = mi
        kennzahlen.append(kz)
    return dict(schluessel=laengen_schluessel(gr), profil=g.profil, werkstoff=g.werkstoff, oberflaeche=g.oberflaeche,
                stange=g.stange, ausgenommen=info["ausgenommen"], basis_lieferbar=info["basis_lieferbar"],
                zu_kurz=bool(info.get("zu_kurz")),
                naht=any(t.drehung == opt.FEST for t in g.teile),
                automatisch=bool(info["zeilen"]) and all(z.get("automatisch") for z in info["zeilen"]),
                max_werkstueck=(m or {}).get("max_stange"), saege=saege,
                spann=dict(endbeschnitt=g.endbeschnitt, greiferrest=g.greiferrest, kerf=g.kerf),
                teile=len(g.teile), varianten=kennzahlen), plaene


def je_werkstueck_kosten(kopf, k, tabellen, sn=False):
    """Kosten, die je geladenem Werkstück (Stange auf der Maschine) entstehen: Stangenwechsel der Maschine (sn=True:
    Stangenwechsel SN, Gruppe mit fester Schweißnaht-Lage) und Arbeitsschritte mit Zeit je Stange. Ergebnis (€, fehlt)."""
    zb = zeitbasis(kopf, k, tabellen)
    schritt = {z.get("schritt"): z for z in zb["schritte"]}
    _, s_sw = _schritt_satz(zb, schritt.get("Stangenwechsel"))
    wechsel = zb["maschine"].get("stangenwechsel")
    eur = stangenwechsel_zeiten(zb["maschine"])[1 if sn else 0] / 3600 * s_sw
    for z in zb["schritte"]:
        if z.get("schritt") not in SCHRITTE_FEST and (z.get("bezug") or "Teil") == "Stange":
            eur += _n(z.get("zeit")) / 3600 * _schritt_satz(zb, z)[1]
    return eur, None if wechsel is not None else "Stangenwechsel der Maschine fehlt"


def laenge_parameter(kopf, k, tabellen, einst, naht=False):
    """Kostensätze der zentralen Lieferlängen-Entscheidung (Patrick 24.11.2026: 12 m nur bei echtem
    Gesamtkostenvorteil, eine Logik für das ganze Programm): je Beladung der Maschine (Stangenwechsel, Arbeitsschritte
    je Stange), je Zuschnitt beim Lieferanten, Handhabung/Transport je langer Lieferstange (über laenge_handling_ab),
    Mindestersparnis (€ und %), Reststückwert nur mit Lager und Reststücken."""
    je_ws, fehlt_ws = je_werkstueck_kosten(kopf, k, tabellen, sn=naht) if tabellen else (0.0, None)
    return dict(je_ws=je_ws, fehlt_ws=fehlt_ws, je_zs=_n(einstellung_wert(einst, "zuschnitt_kosten")),
                handling=_n(einstellung_wert(einst, "laenge_handling_eur")),
                handling_ab=_n(einstellung_wert(einst, "laenge_handling_ab")),
                min_eur=_n(einstellung_wert(einst, "laenge_mindest_eur")),
                min_anteil=_n(einstellung_wert(einst, "laenge_mindest_anteil")),
                reste=reste_an(einst), restwert=_n(einstellung_wert(einst, "restwert_anteil")),
                min_rest=_n(einstellung_wert(einst, "rest_min_laenge")),
                min_nutz=_n(einstellung_wert(einst, "rest_min_nutz")))


def lange_stangen(laengen, par):
    """Anzahl Lieferstangen, die als lang gelten (Handhabung/Transport, laenge_handling_ab; 0 = keine)."""
    ab = par.get("handling_ab") or 0
    return sum(1 for x in laengen if ab and x > ab + EPS)


def laenge_vorteil(basis_gesamt, kand_gesamt, par):
    """Zentrale Entscheidung: lohnt die andere Lieferlänge (z. B. 12 m mit Zuschnitt) gegenüber der Basis? Nur, wenn
    die Gesamtkosten (Material + Beladungen + Zuschnitt + Handhabung − Reststückwert) um mindestens min_eur UND
    min_anteil sinken. Ergebnis dict(lohnt, ersparnis, anteil, warum)."""
    if basis_gesamt is None or kand_gesamt is None:
        return dict(lohnt=False, ersparnis=None, anteil=None, warum="Preis fehlt")
    ersparnis = basis_gesamt - kand_gesamt
    anteil = ersparnis / basis_gesamt if basis_gesamt > 0 else 0.0
    grenzen = f"Grenzen {zahl(par['min_eur'])} € und {zahl(100 * par['min_anteil'], 1)} %"
    if ersparnis > EPS and ersparnis + EPS >= par["min_eur"] and anteil + 1e-9 >= par["min_anteil"]:
        return dict(lohnt=True, ersparnis=ersparnis, anteil=anteil, warum=f"{grenzen} erreicht")
    if ersparnis > EPS:
        warum = f"Ersparnis {zahl(ersparnis)} € ({zahl(100 * anteil, 1)} %) unter den {grenzen}"
    elif ersparnis < -EPS:
        warum = f"{zahl(-ersparnis)} € teurer"
    else:
        warum = "gleiche Gesamtkosten"
    return dict(lohnt=False, ersparnis=ersparnis, anteil=anteil, warum=warum)


def reste_wert(g, reste_mm, preis_je_mm, par):
    """Wert der wirtschaftlich verwertbaren Reststücke (nur mit Lager und Reststücken, sonst 0): verwertbar wie im
    Lager (nesting.verwertbar: Mindestlänge, Spannbereich, Schnitt), bewertet mit Meterpreis × Restwert-Anteil."""
    from . import nesting
    if not par.get("reste") or not preis_je_mm:
        return 0.0, 0.0
    mm = sum(r for r in reste_mm or () if nesting.verwertbar(g, r, par["min_rest"], par["min_nutz"] or 0.0))
    return mm * preis_je_mm * par["restwert"], mm


def laengen_bewerten(vg, kopf, positionen, k, tabellen, einst):
    """Kosten je Variante und Empfehlung für eine Gruppe aus laengen_vergleich_gruppe. Gesamtkosten = Material
    (Lieferstangen × Preis der Lieferlänge) + je Werkstück (Stangenwechsel, Arbeitsschritte je Stange) + Zuschnitt
    beim Lieferanten (Anzahl × Kosten je Zuschnitt). Laserzeit, Teile und Schnittwege sind in allen Varianten gleich.
    Ein Reststückwert wird nicht angerechnet (keine Reststückverwaltung). Fehlende Angaben werden nie als 0
    bewertet: dann 'Vergleich nicht möglich'. Ergebnis dict(varianten=[Kennzahlen + material, werkstueck_kosten,
    zuschnitt_kosten, gesamt, fehlt], empfehlung, titel, begruendung, beste=Länge der empfohlenen Variante)."""
    from types import SimpleNamespace
    gr = (vg["profil"], vg["werkstoff"], vg["oberflaeche"], vg["stange"])
    kgm = kg_je_m(vg["profil"], vg["werkstoff"], k)
    par = laenge_parameter(kopf, k, tabellen, einst, naht=vg.get("naht", False))
    je_ws, fehlt_ws, je_zs = par["je_ws"], par["fehlt_ws"], par["je_zs"]
    spann = SimpleNamespace(**(vg.get("spann") or dict(endbeschnitt=0.0, greiferrest=0.0, kerf=0.0)))
    varianten = []
    for v in vg["varianten"]:
        v = dict(v)
        preis, fehlt = lieferstange_preis(gr, v["laenge"], v["laenge"] / 1000 * kgm if kgm is not None else None,
                                          kopf, positionen, k, tabellen, einst)
        v["fehlt"] = [f for f in (fehlt,) if f]
        v["preis_stange"] = preis
        v["material"] = preis * v["lieferstangen"]
        v["werkstueck_kosten"] = je_ws * v["werkstuecke"]
        v["zuschnitt_kosten"] = je_zs * v["zuschnitte"]
        v["handling_kosten"] = par["handling"] * lange_stangen([v["laenge"]] * v["lieferstangen"], par)
        v["rest_wert"], v["rest_verwertbar_mm"] = reste_wert(spann, v.get("reste_mm"),
                                                             preis / v["laenge"] if v["laenge"] else 0.0, par)
        v["gesamt"] = v["material"] + v["werkstueck_kosten"] + v["zuschnitt_kosten"] + v["handling_kosten"] \
            - v["rest_wert"]
        v["verschnitt_anteil"] = v["verschnitt_mm"] / v["material_mm"] if v["material_mm"] else 0
        if v.get("mischung"):
            mi = v["mischung"] = dict(v["mischung"])
            pb, fb = lieferstange_preis(gr, vg["stange"], vg["stange"] / 1000 * kgm if kgm is not None else None,
                                        kopf, positionen, k, tabellen, einst)
            mi["fehlt"] = [f for f in (fehlt, fb) if f]
            mi["material"] = preis * mi["lang"] + pb * mi["basis"]
            mi["werkstueck_kosten"] = je_ws * mi["werkstuecke"]
            mi["zuschnitt_kosten"] = je_zs * mi["zuschnitte"]
            mi["handling_kosten"] = par["handling"] * lange_stangen([v["laenge"]] * mi["lang"]
                                                                    + [vg["stange"]] * mi["basis"], par)
            mi["gesamt"] = mi["material"] + mi["werkstueck_kosten"] + mi["zuschnitt_kosten"] + mi["handling_kosten"]
            if mi["gesamt"] >= v["gesamt"] - EPS:       # Mischen nicht günstiger: kein Vorschlag
                del v["mischung"]
        varianten.append(v)
    out = dict(vg, varianten=varianten)
    out["mischung"] = mischung_vorschlag(vg, varianten)
    basis = next((v for v in varianten if v["laenge"] == vg["stange"]), None)
    alt = [v for v in varianten if v["laenge"] != vg["stange"] and not v["fehler"]]
    std = f"{m_text(vg['stange'])}-m-Stangen empfohlen"
    # Teil zu lang für die Stangenlänge des Angebots (laengen_info): wie nicht lieferbar, mit eigenem Text
    nicht = "zu kurz für ein Teil" if vg.get("zu_kurz") else "nicht lieferbar"
    if vg["ausgenommen"]:
        return dict(out, empfehlung=LAENGE_STANDARD, titel=std, beste=vg["stange"],
                    begruendung="Profil ist vom Vergleich der Lieferlängen ausgenommen (Profile: Lieferlängen "
                                "vergleichen = nein).")
    if not alt:
        grund = ("keine weitere Lieferlänge hinterlegt" if not [v for v in varianten if v is not basis]
                 else "; ".join(f"{m_text(v['laenge'])} m: {v['fehler']}" for v in varianten if v["fehler"]))
        if basis is None:
            return dict(out, empfehlung=LAENGE_ANGABEN_FEHLEN, titel="Vergleich nicht möglich – Angaben fehlen",
                        beste=None, begruendung=f"{m_text(vg['stange'])} m ist {nicht} und keine andere "
                                                f"Lieferlänge ist ausführbar ({grund}).")
        return dict(out, empfehlung=LAENGE_STANDARD, titel=std, beste=vg["stange"],
                    begruendung=f"Keine ausführbare andere Lieferlänge ({grund}).")
    # mehrere Längen: die günstigste; bei gleichen Kosten die mit weniger Material, dann die kürzere
    beste = min(alt, key=lambda v: (v["gesamt"], v["material_mm"], v["laenge"]))
    if basis and fehlt_ws and beste["werkstuecke"] != basis["werkstuecke"]:
        beste["fehlt"].append(fehlt_ws)      # verschieden viele Beladungen, aber Stangenwechsel nicht gepflegt
    if basis is None:
        if beste["fehlt"]:
            return dict(out, empfehlung=LAENGE_ANGABEN_FEHLEN, titel="Vergleich nicht möglich – Angaben fehlen",
                        beste=beste["laenge"], begruendung=f"{m_text(vg['stange'])} m ist {nicht}; "
                                                           + "; ".join(beste["fehlt"]) + ".")
        if vg.get("zu_kurz"):
            return dict(out, empfehlung=LAENGE_NUR_ALTERNATIVE, beste=beste["laenge"],
                        titel=f"Teil zu lang für {m_text(vg['stange'])} m – {m_text(beste['laenge'])}-m-Stangen "
                              f"verwenden",
                        begruendung=f"Mindestens ein Teil {vg['profil']} / {vg['werkstoff']} passt nicht auf die "
                                    f"{mm_text(vg['stange'])}-mm-Stange; geplant wird mit der günstigsten "
                                    f"ausführbaren längeren Lieferlänge.")
        return dict(out, empfehlung=LAENGE_NUR_ALTERNATIVE, beste=beste["laenge"],
                    titel=f"{m_text(vg['stange'])} m nicht lieferbar – {m_text(beste['laenge'])}-m-Stangen verwenden",
                    begruendung=f"Für {vg['profil']} / {vg['werkstoff']} ist {mm_text(vg['stange'])} mm nicht als "
                                f"Lieferlänge hinterlegt; es gibt keine {m_text(vg['stange'])}-m-Alternative.")
    fehlt = basis["fehlt"] + [f for f in beste["fehlt"] if f not in basis["fehlt"]]
    if fehlt:
        return dict(out, empfehlung=LAENGE_ANGABEN_FEHLEN, titel="Vergleich nicht möglich – Angaben fehlen",
                    beste=vg["stange"], begruendung="; ".join(fehlt) + ". Ohne diese Angaben ist kein belastbarer "
                                                                       "Kostenvergleich möglich.")
    lb = m_text(beste["laenge"])
    vt = laenge_vorteil(basis["gesamt"], beste["gesamt"], par)
    out["vergleich"] = laenge_kennzahlen(vg, basis, beste, vt)
    zahlen = (f"{lb} m: {zahl(beste['gesamt'])} € statt {zahl(basis['gesamt'])} € "
              f"({beste['lieferstangen']} statt {basis['lieferstangen']} Stangen, {beste['werkstuecke']} statt "
              f"{basis['werkstuecke']} Beladungen"
              + (f", {beste['zuschnitte']} Zuschnitte beim Lieferanten" if beste["zuschnitte"] else "")
              + (f", Handhabung {zahl(beste['handling_kosten'])} €" if beste["handling_kosten"] else "")
              + (f", Reststücke {zahl(beste['rest_wert'])} € statt {zahl(basis['rest_wert'])} € angerechnet"
                 if beste["rest_wert"] or basis["rest_wert"] else "") + ")")
    if vt["lohnt"]:
        return dict(out, empfehlung=LAENGE_ALTERNATIVE, titel=f"{lb}-m-Stangen wirtschaftlich sinnvoll",
                    beste=beste["laenge"], begruendung=f"{zahlen}; Ersparnis {zahl(vt['ersparnis'])} € "
                                                       f"({zahl(100 * vt['anteil'], 1)} %), {vt['warum']}.")
    warum = vt["warum"] if not vt["warum"].endswith("teurer") else f"{lb} m ist {vt['warum']}"
    if beste["material"] < basis["material"] - EPS and vt["ersparnis"] is not None and not vt["lohnt"]:
        warum += (f" – weniger Material ({zahl(basis['material'] - beste['material'])} €), aber Beladungen, Zuschnitt "
                  f"oder Handhabung fressen den Vorteil auf")
    return dict(out, empfehlung=LAENGE_KEIN_VORTEIL, titel=f"Kein ausreichender Kostenvorteil für {lb} m",
                beste=vg["stange"], begruendung=f"{zahlen}; {warum}.")


def laenge_kennzahlen(vg, basis, beste, vt):
    """Kurzvergleich für die Anzeige (Patrick 24.11.2026: „6-Meter-Material: 4 Rohre, 12-Meter-Material: 2 Rohre,
    Materialeinsparung, Verschnitteinsparung, Gesamtkosteneinsparung“)."""
    teile = vg.get("teile") or 0
    return dict(basis_laenge=basis["laenge"], basis_rohre=basis["lieferstangen"], laenge=beste["laenge"],
                rohre=beste["lieferstangen"], zuschnitt=beste["zuschnitt"],
                material_ersparnis=basis["material"] - beste["material"],
                verschnitt_ersparnis=basis["verschnitt_anteil"] - beste["verschnitt_anteil"],
                gesamt_ersparnis=vt["ersparnis"], anteil=vt["anteil"],
                je_teil=(vt["ersparnis"] / teile) if teile and vt["ersparnis"] is not None else None,
                lohnt=vt["lohnt"])


def mischung_vorschlag(vg, varianten):
    """Günstigster Vorschlag 'Mischen' einer Gruppe (nur zum Ansehen, Patrick 28.10.2026): dict(laenge, text,
    gesamt, statt_basis, statt_lang, ersparnis, fehlt) oder None. ersparnis gegenüber der günstigeren der beiden
    reinen Varianten (Stangenlänge des Angebots, falls lieferbar, und die lange Lieferlänge)."""
    basis = next((v for v in varianten if v["laenge"] == vg["stange"] and not v["fehler"]), None)
    beste = None
    for v in varianten:
        mi = v.get("mischung")
        if not mi:
            continue
        vergleich = min(x["gesamt"] for x in (v, basis) if x is not None)
        ersparnis = vergleich - mi["gesamt"]
        if ersparnis > EPS and (beste is None or ersparnis > beste["ersparnis"]):
            beste = dict(laenge=v["laenge"], text=mischung_text(mi, v["laenge"]), gesamt=mi["gesamt"],
                         statt_lang=v["gesamt"], statt_basis=basis["gesamt"] if basis else None, ersparnis=ersparnis,
                         fehlt=mi["fehlt"] + [f for f in (basis or {}).get("fehlt", []) if f not in mi["fehlt"]],
                         mischung=mi)
    return beste


# ------------------------------------------------------------------ Kalkulation
def anbau_offen(p):
    """Unsicher erkanntes Anbauteil aus dem STEP-Import noch nicht bestätigt oder ausgeschlossen (anbau.py)."""
    return not _leer(p.get("anbauteile")) and anbau.offen(anbau.lesen(p["anbauteile"])) > 0


def gravur_anbau(p):
    """Gravur der Anbauteile je Teil [mm] (in 'gravur' enthalten, höchstens so viel wie sie)."""
    if _leer(p.get("anbauteile")):
        return 0.0
    return min(anbau.gravur(anbau.lesen(p["anbauteile"])), _n(p.get("gravur")))


def gravur_artikel(p, kopf=None):
    """Gravur der Artikelnummer je Rohrlaserteil [mm] (Spalte bg_gravur = Schrifthöhe, gravur_text; Patrick
    24.10.2026), zusätzlich zu 'gravur'. Blechteile tragen sie als Zeile Text-Gravur im Blech-Editor. Mit
    'Gravurtext (Platzhalter)' der ausgefüllte Text (längste laufende Nummer), Schrifthöhe leer = 3 mm (D2)."""
    from . import gravur_platzhalter as gp, gravur_text
    if kein_laserteil(p):
        return 0.0
    if gp.vorlage(p):
        h = gp.hoehe(p)
        return sum(gravur_text.laenge(b, h) for b in gp.bereiche(gp.text_fuer(p, kopf)))
    h = _n(p.get("bg_gravur"))
    if h <= 0 or _leer(p.get("artikel")):
        return 0.0
    return gravur_text.laenge(p["artikel"], h)


def bohrbild_offen(p):
    """Gewinde-Vorschlag, Senkung oder Fließlochbohrung noch nicht bestätigt bzw. abgelehnt (bohrbild.py); ohne
    Bohrbild wie früher: Gewinde-Vorschlag da, Gewinde geprüft leer."""
    if not _leer(p.get("bohrbild")):
        from .bohrbild import lesen, offen
        return offen(lesen(p["bohrbild"])) > 0
    return not _leer(p.get("gewinde_vorschlag")) and _leer(p.get("gewinde"))


GEWINDE_TRENNER = re.compile(r";|,(?!\d)|\n")              # Semikolon, Komma (nicht zwischen Ziffern), Zeilenumbruch
GEWINDE_EINTRAG = re.compile(r"(\d+)\s*[x×X*]\s*(\S+)")


def gewinde_lesen(text, gewinde):
    """'Gewinde geprüft' lesen, z. B. '4xM6; 2xM8', '4 x M6, 2×M8'. Ergebnis: ({Gewinde: Anzahl je Teil}, [nicht
    erkannte Angaben]). Gewinde aus den Stammdaten (Groß-/Kleinschreibung egal); eine Angabe ohne Anzahl, mit
    Kommazahl oder mit einem Gewinde, das es nicht gibt, ist nicht erkannt und zählt nicht."""
    namen = {str(g.get("gewinde") or "").upper().replace(" ", ""): g.get("gewinde") for g in gewinde or ()}
    n, fehlt = {}, []
    for teil in GEWINDE_TRENNER.split(str(text or "")):
        teil = teil.strip()
        if not teil:
            continue
        m = GEWINDE_EINTRAG.fullmatch(teil)
        name = namen.get(m.group(2).upper()) if m else None
        if name is None:
            fehlt.append(teil)
        else:
            n[name] = n.get(name, 0) + float(m.group(1))
    return n, fehlt


def gewinde_anzahl(text, gewinde):
    """{Gewinde: Anzahl je Teil} aus 'Gewinde geprüft' (z. B. '4xM6; 2xM8'); nicht erkannte Angaben zählen nicht
    (gewinde_lesen meldet sie, der Status warnt)."""
    n = gewinde_lesen(text, gewinde)[0]
    return {g.get("gewinde"): n.get(g.get("gewinde"), 0.0) for g in gewinde}


def gewinde_unbekannt(text, gewinde):
    """Erste nicht erkannte Angabe in 'Gewinde geprüft' oder None."""
    fehlt = gewinde_lesen(text, gewinde)[1]
    return fehlt[0] if fehlt else None


def gewinde_preis(text, gewinde, preise=None):
    """Preis der Gewinde je Teil [€]: Anzahl × Preis je Gewinde. Gewinde rechnen nur noch mit € je Stück (Patrick
    22.10.2026, keine Zeiten); preise = {Gewinde: €} der Position (in 'Bohrungen prüfen' geändert) gehen vor."""
    anz = gewinde_anzahl(text, gewinde)
    preise = preise or {}
    return sum(anz.get(g.get("gewinde"), 0) * _n(preise.get(g.get("gewinde"), g.get("preis"))) for g in gewinde)


def gewinde_ohne_preis(text, gewinde, preise=None):
    """Erstes Gewinde aus 'Gewinde geprüft' ohne Preis je Stück (rechnet mit 0 €) oder None."""
    anz = gewinde_anzahl(text, gewinde)
    preise = preise or {}
    return next((g.get("gewinde") for g in gewinde if anz.get(g.get("gewinde"))
                 and _leer(preise.get(g.get("gewinde"), g.get("preis")))), None)


def _blech_technik(p):
    from . import blech
    return blech.lesen(p.get("technik")) is not None


def _gewinde_modul():
    from . import gewinde      # erst bei Bedarf: gewinde -> bohrbild -> rechnen
    return gewinde


def gewinde_preise_position(p, kopf=None):
    """{Gewinde: € je Stück}, die in 'Bohrungen prüfen' (bohrbild.py) oder in der Gewindeliste der Position
    (gewinde.py, Preis von Hand je Zeile, geht vor) für diese Position geändert wurden. Mit kopf: der Preis der Stufe
    (Paket H Gewinde je Stufe, zusatz_mehr.GEWINDE_PREISE) geht allem vor; ohne Eintrag bitgleich."""
    out = {}
    if not _leer(p.get("bohrbild")):
        from .bohrbild import gewinde_preise
        out = gewinde_preise(p["bohrbild"])
    if not _leer(p.get("gewinde_liste")):
        from . import gewinde as gw
        out = dict(out, **gw.preise(gw.lesen(p["gewinde_liste"])))
    stufe = zusatz_mehr.gewinde_preise_im_kopf(kopf) if kopf else None
    if stufe:
        for g in stufe:
            w = zusatz_mehr.preis_fuer(stufe, g, p.get("pos")).get("preis")
            if w is not None:
                out[g] = w
    return out


# ------------------------------------------------------------------ Zusatzarbeiten
def zusatz_liste(p):
    """Gewählte Zusatzarbeiten einer Position: [{name, menge, preis, text}] (leere Werte = automatisch)."""
    roh = p.get("zusatz")
    if not roh:
        return []
    try:
        liste = json.loads(roh) if isinstance(roh, str) else roh
    except ValueError:
        return []
    return [z for z in liste if isinstance(z, dict) and z.get("name")] if isinstance(liste, list) else []


def zusatz_text(p):
    """Kurzanzeige in der Positionstabelle, z. B. 'Feuerverzinken; Pulverbeschichten RAL 7016'."""
    return "; ".join(z["name"] + (f" {z['text']}" if z.get("text") else "") for z in zusatz_liste(p))


def zusatz_unbekannt(p, katalog):
    """Erste Zusatzarbeit der Position, die weder einen gespeicherten Preisstand hat noch in den Stammdaten steht."""
    namen = {z.get("name") for z in katalog or ()}
    return next((z["name"] for z in zusatz_liste(p) if z["name"] not in namen and not isinstance(z.get("stand"), dict)),
                None)


def zusatz_vorgabe_s(kz):
    """Vorgabezeit je Teil [s] einer Zusatzarbeit mit Abrechnung €/h (Preisstand oder Stammdatenzeile) oder None."""
    if not kz:
        return None
    if "zeit_s" in kz and "zeit" not in kz:                 # Preisstand
        return kz["zeit_s"] or None
    return _n(kz.get("zeit")) * ZEITEINHEITEN.get(kz.get("zeit_einheit") or "s", 1) or None


def zusatz_ohne_zeit(p, katalog):
    """Erste Zusatzarbeit mit Abrechnung €/h (Schweißen) ohne Sekunden je Teil und ohne Vorgabezeit, sonst None."""
    namen = {z.get("name"): z for z in katalog or ()}
    for e in zusatz_liste(p):
        kz = e.get("stand") if isinstance(e.get("stand"), dict) else namen.get(e["name"])
        if (kz or {}).get("art") == "€/h" and not isinstance(e.get("menge"), (int, float)) \
                and not zusatz_vorgabe_s(kz):
            return e["name"]
    return None


def stundensaetze(tabellen):
    """{Stundensatz-ID: €/h} aus den Stammdaten Stundensätze."""
    return {z["satz_id"]: z.get("satz") for z in (tabellen.get("stundensaetze") or ()) if z.get("satz_id")}


def zusatz_preis(z, saetze=None):
    """Preis je Einheit einer Zusatzarbeit (Stammdatenzeile) und seine Bestandteile:
    Preis = Festpreis + Arbeit + Material inkl. Zuschlag + weiterer Zuschlag, mit
    Arbeit = Zeitaufwand [h] × Stundensatz (Stammdaten Stundensätze oder eigener Satz),
    Material inkl. = Material × (1 + Zuschlag %) bzw. Material + Zuschlag €,
    weiterer Zuschlag = % auf Arbeit, auf Material inkl. oder auf beides.
    Leere Felder zählen 0; ohne die Felder ab Schema 15 ist der Preis der Festpreis (wie bisher). Bei s/Stück ist
    'preis' die Zeit je Stück in s, alles andere zählt nicht. Bei €/h (Schweißen) ist 'preis' der Stundensatz [€/h]
    (Einheit der Menge: Sekunden je Teil), zeit_s die Vorgabezeit je Teil und arbeit deren Betrag; Festpreis,
    Material und Zuschläge zählen nicht.
    Ergebnis: dict(fest, zeit_s, satz, arbeit, material, zuschlag_material, material_inkl, weitere, preis)."""
    fest = _n(z.get("preis"))
    if z.get("art") == "s/Stück":
        return dict(fest=fest, zeit_s=0.0, satz=None, arbeit=0.0, material=0.0, zuschlag_material=0.0,
                    material_inkl=0.0, weitere=0.0, preis=fest)
    if z.get("art") == "€/h":
        satz = (saetze or {}).get(z["satz_id"]) if not _leer(z.get("satz_id")) else z.get("satz")
        zeit_s = _n(zusatz_vorgabe_s(z))
        return dict(fest=0.0, zeit_s=zeit_s, satz=satz, arbeit=zeit_s / 3600 * _n(satz), material=0.0,
                    zuschlag_material=0.0, material_inkl=0.0, weitere=0.0, preis=_n(satz))
    zeit_s = _n(z.get("zeit")) * ZEITEINHEITEN.get(z.get("zeit_einheit") or "min", 60)
    if not _leer(z.get("satz_id")):
        satz = (saetze or {}).get(z["satz_id"])
    else:
        satz = z.get("satz")
    arbeit = zeit_s / 3600 * _n(satz)
    material = _n(z.get("material"))
    zm = _n(z.get("zuschlag_material"))
    zuschlag_m = zm if z.get("zuschlag_material_art") == "€" else material * zm / 100
    material_inkl = material + zuschlag_m
    basis = {"Arbeit": arbeit, "Material": material_inkl}.get(z.get("zuschlag_weitere_basis"), arbeit + material_inkl)
    weitere = basis * _n(z.get("zuschlag_weitere")) / 100
    werkzeug = _n(z.get("werkzeug"))          # CALC-006 (Roadmap Phase 2): Werkzeugkosten je Einheit, leer = 0
    return dict(fest=fest, zeit_s=zeit_s, satz=satz, arbeit=arbeit, material=material, zuschlag_material=zuschlag_m,
                material_inkl=material_inkl, weitere=weitere, werkzeug=werkzeug,
                preis=fest + arbeit + material_inkl + weitere + werkzeug)


def zusatz_stand(z, saetze=None, datum=None):
    """Preisstand einer Zusatzarbeit für die Position (beim Hinzufügen gespeichert, damit spätere Änderungen der
    Stammdaten alte Angebote nicht verändern): Abrechnung, Preis je Einheit, Mindestbetrag, Fremdleistung,
    Angebotstext und Datum."""
    import datetime
    pr = zusatz_preis(z, saetze)
    stand = dict(art=z.get("art"), preis=pr["preis"], mindest=z.get("mindest"),
                 fremd=z.get("fremd"), angebotstext=z.get("angebotstext"),
                 datum=datum or datetime.date.today().isoformat())
    if z.get("art") == "€/h":          # Preis = Stundensatz, dazu die Vorgabezeit je Teil
        stand["zeit_s"] = pr["zeit_s"] or None
    elif pr["zeit_s"]:                 # Zeitaufwand je Einheit für die Zeiten (ändert den Preis nicht)
        stand["arbeit_s"] = pr["zeit_s"]
    for n in ("bezug", "faktor", "mindest_teil", "formel", "wertetabelle", "tabelle_nach"):
        # Plan Abrechnungsregeln 28.10.2026, Formel/Wertetabelle Plan PROfirst G3 (nur gesetzte)
        if not _leer(z.get(n)):
            stand[n] = z[n]
    if not _leer(z.get("formel")) or not _leer(z.get("wertetabelle")):
        stand["satz"] = pr["satz"]          # Stundensatz H der Formel wie beim Hinzufügen
    stand["regeln"] = "ja"             # ab 28.10.2026: Arbeitsgang-Regeln mit Preis gelten (ältere Stände: nein)
    r = zusatz_ruesten(z, saetze)      # Plan X5: Rüstzeit je Los mit dem Stundensatz beim Hinzufügen
    if r["min"]:
        stand.update(ruestzeit=r["min"], ruest_bezug=r["bezug"], ruest_satz=r["satz"])
    if not _leer(z.get("zeitart")):
        stand["zeitart"] = z["zeitart"]
    for n in ("lernkurve", "staffel", "fracht_fremd", "tage_fremd", "sperr_ab_m", "sperr_ab_kg", "sperr_zuschlag"):
        if not _leer(z.get(n)):            # Paket 2c (zusatz_mehr.py): nur gesetzte, alte Stände bleiben gleich
            stand[n] = z[n]
    return stand


def zusatz_ruesten(z, saetze=None):
    """Rüstzeit je Los einer Zusatzarbeit (Plan X5, Patrick 12.11.2026): dict(min, bezug, satz, eur) mit eur =
    Rüstzeit [min] / 60 × Stundensatz der Zusatzarbeit (Stammdatenzeile oder Preisstand). bezug: Angebot (Vorgabe),
    Position oder Abmessung. Gewinde, Senken, Flowdrill und Bohren (nur € je Stück) und s/Stück haben keine
    Rüstzeit; ohne Stundensatz ist eur 0 (Prüfspalte warnt), es wird kein Satz erfunden."""
    from .zusatz_regeln import nur_stueck
    leer = dict(min=0.0, bezug=None, satz=None, eur=0.0)
    if not z or nur_stueck(z.get("name")) or z.get("art") == "s/Stück" or not _n(z.get("ruestzeit")):
        return leer
    if "ruest_satz" in z:                                       # Preisstand
        satz = z["ruest_satz"]
    elif not _leer(z.get("satz_id")):
        satz = (saetze or {}).get(z["satz_id"])
    else:
        satz = z.get("satz")
    bezug = z.get("ruest_bezug") if z.get("ruest_bezug") in ("Angebot", "Position", "Abmessung") else "Angebot"
    return dict(min=_n(z["ruestzeit"]), bezug=bezug, satz=satz, eur=_n(z["ruestzeit"]) / 60 * _n(satz))


def oberflaeche(p, k):
    """Außenfläche eines Teils [m²] = Umfang × Länge (ohne Stirnflächen und Innenseite); virtuelles Bauteil
    anteilig."""
    pr = k.profile.get(p.get("profil_id"))
    if not pr or _leer(p.get("laenge")) or pr.get("a") is None:
        return None
    u = opt.umfang(pr.get("form"), pr["a"], pr.get("b"), pr.get("wand"), flaeche_wirksam(pr), p.get("profil_id"),
                   profil_im_angebot(pr, None, p.get("profil_id"), p.get("werkstoff_id"), k).get("r_aussen"),
                   wand_flansch=pr.get("wand_max"))
    if not u:
        return None
    m2 = u * p["laenge"] / 1e6
    # virtuelles Bauteil (Winkel/U aus größerem Profil, offenes Rohr): Fläche im Verhältnis Teil zu ganzem Profil
    # (dünne Wand: Fläche ~ Querschnitt), sonst zahlt der Kunde das Pulvern des abgeschnittenen Schenkels
    g = virtuell.gewicht(p, (k.werkstoffe.get(p.get("werkstoff_id")) or {}).get("dichte"))
    kgm = kg_je_m(p.get("profil_id"), p.get("werkstoff_id"), k) if g is not None else None
    if g is not None and kgm:
        m2 *= min(1.0, g / (kgm * p["laenge"] / 1000))
    return m2


def flaeche_innen_aussen(p, k):
    """Innen- und Außenfläche eines Teils [m²] (Strahlen, Verzinken innen): geschlossene Rohre Außenfläche ×
    (Umfang außen + innen) ÷ Umfang außen, innen = außen − 2π × Wand (rund) bzw. − 8 × Wand (eckig); offene Profile
    und Träger haben in der Außenfläche schon beide Seiten. Ohne Wand die Außenfläche."""
    m2 = oberflaeche(p, k)
    pr = k.profile.get(p.get("profil_id")) or {}
    s, form = pr.get("wand"), pr.get("form")
    if m2 is None or not _zahl(s) or form not in ("Rundrohr", "Quadratrohr", "Rechteckrohr", rp_profile.FORM):
        return m2
    a, b = _n(pr.get("a")), _n(pr.get("b")) or _n(pr.get("a"))
    aussen = math.pi * a if form == "Rundrohr" else 2 * (a + b)
    innen = aussen - (2 * math.pi * s if form == "Rundrohr" else 8 * s)
    return m2 * (aussen + max(innen, 0.0)) / aussen if aussen > 0 else m2


def zusatz_menge_auto(art, p, k):
    """Vorschlag Menge je Teil: kg = Teilegewicht, m² = Außenfläche (Blech: beide Seiten, blech.oberflaeche), m =
    Teilelänge, €/h: keine (Sekunden je Teil von Hand bzw. Vorgabezeit, zusatz_vorgabe_s), sonst 1 Stück."""
    if art == "€/h":
        return None
    if art == "€/kg" and ist_zukaufteil(p):          # Zukaufteil: Gewicht je Teil der Position
        g = p.get("gewicht_teil")
        return float(g) if isinstance(g, (int, float)) and g > 0 else None
    if art == "€/kg":
        g = virtuell.gewicht(p, (k.werkstoffe.get(p.get("werkstoff_id")) or {}).get("dichte"))
        if g is not None:                           # virtuelles Bauteil: Gewicht aus dem Volumen (wie position_werte)
            return g
        kgm = kg_je_m(p.get("profil_id"), p.get("werkstoff_id"), k)
        return kgm * p["laenge"] / 1000 if kgm is not None and not _leer(p.get("laenge")) else None
    if art == "€/m²" and ist_zukaufteil(p):          # Blech (Blech-Editor/STEP): beide Seiten ohne Löcher
        from . import blech
        e = blech.lesen(p.get("technik"))
        return blech.oberflaeche(e) if e else None
    if art == "€/m²":
        return oberflaeche(p, k)
    if art == "€/m":
        return p["laenge"] / 1000 if not _leer(p.get("laenge")) else None
    return 1.0


def zusatz_werte(p, k, tabellen, kopf=None):
    """Zusatzarbeiten einer Position je Teil: [{name, art, einheit, menge, preis, betrag, zeit, fremd, text,
    angebotstext, mindest, arbeit_s, auto, regel, quelle}]. betrag = € je Teil (ohne Mindestbetrag je Angebot, mit
    Mindestbetrag je Teil), zeit = s je Teil (Art s/Stück, kommt zur Laserzeit), arbeit_s = eigene Arbeitszeit je Teil
    für die Zeiten (€/h: die Zeit; sonst Zeitaufwand der Stammdaten × Menge, ohne Zeitaufwand Betrag ÷ Stundensatz
    der Einstellung zusatz_stundensatz; Fremdleistungen, s/Stück und €/Angebot 0). Bei €/h ist menge die Zeit je Teil in s (von Hand, sonst Vorgabezeit), preis der Stundensatz, betrag = s / 3600
    × €/h. Unbekannte Namen werden ausgelassen (Status zeigt eine Warnung).
    Arbeitsgang-Regeln (zusatz_regeln.py, Plan Abrechnungsregeln): automatische Zusatzarbeiten kommen dazu (auto =
    True); eine passende Regel mit Preis setzt Abrechnung, Preis, Menge aus, Faktor und Mindestbetrag je Teil, aber
    nur bei Preisständen ab 28.10.2026 (Merker 'regeln') und automatischen, damit alte Angebote gleich bleiben. Werte
    von Hand in der Position (Menge, Preis) gehen vor. regel = Name der Regel, deren Preis gilt.
    Zusatzarbeiten je Staffel (16.12.2026, zusatz_mehr): ein Preis je Stufe im Kopf (zusatz_mehr.ZUSATZ_PREISE) geht
    allem vor, danach die Preisstaffel am Eintrag (preis_staffel, angewendet in _zusatz_umlegen); dazu Fixanteil je
    Auftrag und Mindestbetrag der Stufe. Neue Felder im Ergebnis nur, wenn sie genutzt werden (sonst bitgleich)."""
    from . import zusatz_regeln as zr
    katalog = {z.get("name"): z for z in tabellen.get("zusatzarbeiten") or ()}
    saetze = stundensaetze(tabellen)
    regeln = [r for r in tabellen.get("arbeitsgang_regeln") or () if zr.aktiv(r)]
    gewinde = tabellen.get("gewinde") or ()
    satz_zeit = _n((tabellen.get("einstellungen") or {}).get("zusatz_stundensatz"))
    liste = zusatz_liste(p)
    if regeln and not ist_baugruppe(p):
        liste = liste + zr.automatische(p, kopf, k, tabellen, {e["name"] for e in liste})
    stufen_preise = zusatz_mehr.preise_im_kopf(kopf)
    out = []
    for e in liste:
        stand = e.get("stand") if isinstance(e.get("stand"), dict) else None   # Preisstand beim Hinzufügen
        kz = stand or katalog.get(e["name"])
        if kz is None:
            continue
        mit_regeln = bool(regeln) and (e.get("auto") or (stand or {}).get("regeln") == "ja")
        r = zr.preisregel(e["name"], p, kopf, k, gewinde, regeln) if mit_regeln else None
        art = kz.get("art")
        if r and not _leer(r.get("art")) and not _leer(r.get("preis")) and not zr.nur_stueck(e["name"]):
            art = r["art"]
        bezug = r.get("menge_art") if r and r.get("menge_art") not in (None, "", "automatisch") else kz.get("bezug")
        faktor = _n(r.get("faktor")) if r and not _leer(r.get("faktor")) else _n(kz.get("faktor")) or 1.0
        if isinstance(e.get("menge"), (int, float)):
            menge = e["menge"]
        elif art in ("€/h", "€/Angebot", "s/Stück") or bezug in (None, "", "automatisch") and faktor == 1.0:
            menge = zusatz_menge_auto(art, p, k)
        else:
            m = zr.menge_bezug(bezug, art, p, k, gewinde, r)
            menge = m * faktor if m is not None else None
        if art == "€/h" and menge is None:
            menge = zusatz_vorgabe_s(kz)
        ueber = zusatz_mehr.preis_fuer(stufen_preise, e["name"], p.get("pos")) if stufen_preise else {}
        nur_st = zr.nur_stueck(e["name"])
        preis_stufe = ueber.get("preis") if art != "s/Stück" else None      # s/Stück: Laserzeit, kein Preis
        staffel_eintrag = e.get("preis_staffel") if preis_stufe is None and art not in ("€/h", "s/Stück", "€/Angebot") \
            and isinstance(e.get("preis_staffel"), str) and zusatz_mehr.ab_tabelle(e["preis_staffel"]) else None
        formel_preis = None
        if art == "€/Stück" and not zr.nur_stueck(e["name"]) and zusatz_formel.hat_formel(kz):
            # Plan PROfirst G3: Preis je Teil aus Formel/Wertetabelle (Stückzahl 1 je Teil)
            satz_h = kz.get("satz") if stand else zusatz_preis(kz, saetze)["satz"]
            formel_preis = zusatz_formel.preis(kz, p, k, tabellen, satz_h)
        if preis_stufe is not None:
            preis = preis_stufe
        elif isinstance(e.get("preis"), (int, float)):
            preis = e["preis"]
        elif r and not _leer(r.get("preis")):
            preis = _n(r["preis"])
        elif formel_preis is not None:
            preis = formel_preis
        else:
            preis = _n(kz.get("preis")) if stand else zusatz_preis(kz, saetze)["preis"]
        wert = _n(menge) * preis / (3600 if art == "€/h" else 1)
        # Paket 2c (zusatz_mehr.py): Lernkurve nach Stückzahl (CALC-007) und Sperrgut-Zuschlag (CALC-019)
        faktor_mehr = faktor_sperr = 1.0
        if art not in ("s/Stück", "€/Angebot") and not zr.nur_stueck(e["name"]):
            faktor_sperr = zusatz_mehr.sperr_faktor(
                kz, p.get("laenge"), zusatz_menge_auto("€/kg", p, k) if _n(kz.get("sperr_ab_kg")) else None)
            # Preis der Stufe gilt schon für die Menge: ohne Lernkurve (Plan Zusatzarbeiten je Staffel, Frage 4)
            faktor_mehr = (1.0 if preis_stufe is not None else zusatz_mehr.lernfaktor(kz, p.get("stueck"))) * faktor_sperr
        wert *= faktor_mehr
        mindest_teil = _n(r.get("mindest_teil")) if r and not _leer(r.get("mindest_teil")) else _n(kz.get("mindest_teil"))
        if mindest_teil and art not in ("s/Stück", "€/Angebot"):
            wert = max(wert, mindest_teil)
        # CALC-008: Preisstaffel im Angebot, nur ohne Preis von Hand, Regel oder Formel (rechnen._zusatz_umlegen)
        staffel = kz.get("staffel") if art not in ("€/h", "s/Stück", "€/Angebot") and not isinstance(
            e.get("preis"), (int, float)) and not (r and not _leer(r.get("preis"))) and formel_preis is None \
            and preis_stufe is None and not staffel_eintrag else None
        if kz.get("fremd") == "ja" or art in ("s/Stück", "€/Angebot"):
            arbeit_s = 0.0
        elif art == "€/h":
            arbeit_s = _n(menge)
        elif stand and "arbeit_s" in stand:
            arbeit_s = _n(stand["arbeit_s"]) * _n(menge)
        else:   # Stammdaten (auch für Preisstände ohne Zeitaufwand, die Zeit ändert den Preis nicht)
            kat = katalog.get(e["name"])
            arbeit_s = _n(zusatz_preis(kat, saetze)["zeit_s"]) * _n(menge) if kat else 0.0
        if not arbeit_s and kz.get("fremd") != "ja" and art == "€/Stück":
            # Bohren, Senken, Flowdrill, Einnietmuttern, Reiben ohne Zeitaufwand: Zeit je Stück aus Grundzeit und
            # Wand (Plan Gewinde mit Zeiten 16.12.2026, P6); Preis bleibt € je Stück
            t_st = _gewinde_modul().zusatz_zeit(e["name"], p, k, tabellen.get("einstellungen"))
            if t_st is not None:
                arbeit_s = t_st * _n(menge)
        arbeit_satz = None
        if not arbeit_s and kz.get("fremd") != "ja" and art not in ("s/Stück", "€/Angebot", "€/h") and satz_zeit > 0:
            # Patrick 27.11.2026: eigene Zusatzarbeit ohne Zeitaufwand: Zeit = Preis ÷ Stundensatz (Einstellung
            # zusatz_stundensatz); ändert keinen Preis, nur Zeiten und Personalzeit
            basis = wert
            if vk_fest(e):      # Preis = Verkauf: Zeit aus den internen Kosten, nicht aus dem Verkaufspreis
                ke = float(e["kosten"]) if isinstance(e.get("kosten"), (int, float)) else (
                    _n(kz.get("preis")) if stand else zusatz_preis(kz, saetze)["preis"])
                if vk_fest(e) and ueber.get("kosten") is not None:
                    ke = ueber["kosten"]
                basis = _n(menge) * ke
            arbeit_s = basis / satz_zeit * 3600
            arbeit_satz = satz_zeit
        out.append(dict(name=e["name"], art=art, einheit=ZUSATZ_EINHEIT.get(art, ""), menge=menge, preis=preis,
                        betrag=0.0 if art in ("s/Stück", "€/Angebot") else wert,
                        pauschal=wert if art == "€/Angebot" else 0.0, zeit=wert if art == "s/Stück" else 0.0,
                        fremd=kz.get("fremd") == "ja", text=e.get("text"),
                        # A2 (11.11.2026): Mindestbetrag je Angebot der Regel vor dem der Zusatzarbeit
                        mindest=_n(r["mindest"]) if r and not _leer(r.get("mindest")) else _n(kz.get("mindest")),
                        angebotstext=kz.get("angebotstext") or e["name"], arbeit_s=arbeit_s,
                        auto=bool(e.get("auto")), regel=(r or {}).get("name") or e.get("regel"),
                        quelle=e.get("quelle"), zeitart=kz.get("zeitart") or None,
                        ruesten=zusatz_ruesten(dict(kz, name=e["name"]), saetze),
                        staffel=staffel or None, faktor_mehr=faktor_mehr,
                        mindest_teil=mindest_teil if art not in ("s/Stück", "€/Angebot") else 0.0,
                        fracht=_n(kz.get("fracht_fremd")) if kz.get("fremd") == "ja" else 0.0))
        # Zusatzarbeiten je Staffel (16.12.2026): Felder nur, wenn genutzt (alte Angebote bleiben bitgleich)
        if preis_stufe is not None:
            out[-1]["quelle_preis"] = zusatz_mehr.QUELLE_STUFE
        if staffel_eintrag:
            out[-1].update(preis_staffel=staffel_eintrag, faktor_sperr=faktor_sperr)
            if arbeit_satz:
                out[-1]["arbeit_satz"] = arbeit_satz
        if not nur_st and art != "s/Stück":
            fix = ueber.get("fix") if ueber.get("fix") is not None else zusatz_mehr.zahl(e.get("fix"))
            if fix:
                out[-1]["fix"] = fix
            if ueber.get("mindest") is not None:
                out[-1]["mindest"] = ueber["mindest"]
        if vk_fest(e) and art not in ("s/Stück",):
            # Zusatzarbeiten flexibel (Patrick 23.11.2026): Preis je Einheit ist der Verkaufspreis (ohne Zuschlag und
            # Gewinn); interne Kosten je Teil = Menge × Preis des Preisstands bzw. der Stammdaten (Kostenpreis)
            kosten_einheit = _n(kz.get("preis")) if stand else zusatz_preis(kz, saetze)["preis"]
            if isinstance(e.get("kosten"), (int, float)):
                kosten_einheit = float(e["kosten"])
            if ueber.get("kosten") is not None:      # interne Kosten der Stufe (Preis = Verkauf)
                kosten_einheit = ueber["kosten"]
            kosten = _n(menge) * kosten_einheit / (3600 if art == "€/h" else 1)
            out[-1].update(vk=True, kosten_teil=0.0 if art == "€/Angebot" else kosten,
                           kosten_pauschal=kosten if art == "€/Angebot" else 0.0)
            if staffel_eintrag and arbeit_satz:
                out[-1]["kosten_einheit"] = kosten_einheit
    return out


def vk_fest(e):
    """True, wenn der Preis einer Zusatzarbeit der Position der Verkaufspreis je Einheit ist (Haken „Preis =
    Verkaufspreis“, Patrick 23.11.2026): ohne Zuschlag Fertigung/Fremdleistung und ohne Gewinn im Stückpreis."""
    return (e or {}).get("vk") in ("ja", True)


def zusatz_vk_teil(zus):
    """(Verkaufspreis, interne Kosten) je Teil der Zusatzarbeiten mit Haken „Preis = Verkaufspreis“ (Einträge aus
    _zusatz_umlegen); (0, 0) ohne solche Einträge."""
    vk = [e for e in zus or () if e.get("vk")]
    if not vk:
        return 0.0, 0.0
    kosten = 0.0
    for e in vk:
        k = _n(e.get("kosten_teil"))
        if e.get("art") == "€/Angebot":       # pauschal: Kosten im Verhältnis wie der umgelegte Verkaufspreis
            p = _n(e.get("pauschal"))
            k = _n(e.get("kosten_pauschal")) * (_n(e.get("teil")) / p) if p else 0.0
        kosten += k             # Mindestbetrag und Rüsten heben den Preis, nicht die Kosten
    return sum(_n(e.get("teil")) for e in vk), kosten


def zahl(w, stellen=2):
    """Kurze Zahl für Texte: 2,35 / 1 (ohne unnötige Nachkommastellen)."""
    if not isinstance(w, (int, float)):
        return "?"
    t = f"{w:.{stellen}f}"
    return (t.rstrip("0").rstrip(".") if "." in t else t).replace(".", ",")


KONTUR_TOL = 0.5     # mm, STEP-Teilwerte sind je auf 0,1 mm gerundet
KONTUR_GRENZEN = (10.0, 50.0)       # Vorgabe klein bis / mittel bis [mm], wenn die Maschine keine Werte hat
KONTUR_FAKTOREN = (3.0, 8.0)        # Vorgabe klein bis / mittel bis [× Wandstärke] (Patrick 21.10.2026, B1a/B2a)
KONTUR_MIN_WAND = fertigungsregeln.LOCH_MIN   # Kontur ab 0,7 × Wand meist schneidbar, darunter prüfen (21.10.2026)
MARKIERLOCH = 0.5                   # Markierloch Ø0,5 (Fließlochbohrung): gewollt kleiner als die Wand, keine Warnung
KONTUR_ZU_KLEIN = "Kontur kleiner als 0,7 × Wandstärke, Schneidbarkeit prüfen (ggf. nur gravieren und aufbohren)"
KLASSEN_FELDER = ("klein_n", "klein_mm", "mittel_n", "mittel_mm", "gross_n", "gross_mm")


def kontur_grenzen(m):
    """(klein bis, mittel bis) [mm] der Maschine; ohne gültige Werte die Vorgabe. Zweites Ergebnis: True = Vorgabe."""
    kl, mi = (m or {}).get("kontur_klein"), (m or {}).get("kontur_mittel")
    if isinstance(kl, (int, float)) and isinstance(mi, (int, float)) and 0 < kl < mi:
        return (float(kl), float(mi)), False
    return KONTUR_GRENZEN, True


def kontur_faktoren(m):
    """(klein bis, mittel bis) [× Wandstärke] der Maschine; ohne gültige Werte die Vorgabe 3 und 8."""
    kl, mi = (m or {}).get("kontur_klein_wand"), (m or {}).get("kontur_mittel_wand")
    if isinstance(kl, (int, float)) and isinstance(mi, (int, float)) and 0 < kl < mi:
        return float(kl), float(mi)
    return KONTUR_FAKTOREN


def kontur_regel(m, wand):
    """Regel der Konturklassen für eine Position: (klein bis, mittel bis [mm], klein bis, mittel bis [× Wand],
    Wandstärke); ohne Wandstärke nur die mm-Grenzen (klein bis, mittel bis)."""
    grenzen = kontur_grenzen(m)[0]
    if not isinstance(wand, (int, float)) or wand <= 0:
        return grenzen
    return grenzen + kontur_faktoren(m) + (round(float(wand), 2),)


def wand_position(p, k):
    """Wandstärke für Schneiddaten und Konturklassen einer Position (größte Wandstärke des Profils) oder None."""
    pr = k.profile.get(p.get("profil_id")) if k and not _leer(p.get("profil_id")) else None
    return wand_schneiden(pr) if pr else None


def kontur_klasse(groesse, regel):
    """0 = klein, 1 = mittel, 2 = groß: die strengere (kleinere, langsamere) Einteilung nach Hüllmaß (mm-Grenzen) und
    nach Hüllmaß ÷ Wandstärke (Faktoren, nur wenn die Regel eine Wandstärke hat), z. B. Ø 20 bei 8 mm Wand: 20 ≤ 3 × 8,
    also klein statt mittel. Genau auf der Grenze zählt die kleinere Klasse."""
    g = round(groesse, 2)   # Ø10 genau auf der Grenze zählt als klein
    c = 0 if g <= regel[0] else 1 if g <= regel[1] else 2
    if len(regel) >= 5 and regel[4] > 0:
        c = min(c, 0 if g <= round(regel[2] * regel[4], 2) else 1 if g <= round(regel[3] * regel[4], 2) else 2)
    return c


def grenzen_text(grenzen):
    """(10, 50) -> '10/50'; mit Faktoren und Wandstärke (10, 50, 3, 8, 4) -> '10/50; 3×/8× Wand 4'."""
    text = "/".join(zahl(g, 1) for g in grenzen[:2])
    if len(grenzen) >= 5:
        text += f"; {zahl(grenzen[2], 1)}×/{zahl(grenzen[3], 1)}× Wand {zahl(grenzen[4])}"
    return text


def konturen_text(liste, enden=()):
    """[(Hüllmaß, Schnittweg)] -> '10x31,4; 40x91,4' (Spalte Konturen der Position); enden = [('A' oder 'E',
    Hüllmaß, Schnittweg)] für Anfangs- und Endschnitt stehen vorn: 'A:40x149,7; E:40x149,7; 10x31,4'."""
    teile = [f"{a}:{zahl(round(g, 2))}x{zahl(round(lg, 1), 1)}" for a, g, lg in enden]
    return "; ".join(teile + [f"{zahl(round(g, 2))}x{zahl(round(lg, 1), 1)}" for g, lg in liste])


def konturen_lesen(text, mit_art=False):
    """'A:40x149,7; 10x31,4' -> [(40.0, 149.7), (10.0, 31.4)], mit_art: [('A', 40.0, 149.7), ('', 10.0, 31.4)]
    (A = Anfangsschnitt, E = Endschnitt, '' = Innenkontur); unlesbare Teile werden übergangen."""
    out = []
    for teil in str(text or "").replace("×", "x").split(";"):
        art, _, rest = teil.strip().rpartition(":")
        a, _, b = rest.partition("x")
        try:
            g, lg = float(a.replace(",", ".")), float(b.replace(",", "."))
        except ValueError:
            continue
        art = art.strip().upper()
        out.append((art if art in ("A", "E") else "", g, lg) if mit_art else (g, lg))
    return out


def grenzen_lesen(text):
    """'8/45' -> (8.0, 45.0), '10/50; 3×/8× Wand 4' -> (10.0, 50.0, 3.0, 8.0, 4.0), sonst None."""
    zahlen = re.fullmatch(r"\s*([\d.,]+)\s*/\s*([\d.,]+)\s*(?:;\s*([\d.,]+)\s*×\s*/\s*([\d.,]+)\s*×\s*Wand\s*"
                          r"([\d.,]+)\s*)?", str(text or ""))
    if not zahlen:
        return None
    try:
        werte = [float(x.replace(",", ".")) for x in zahlen.groups() if x is not None]
    except ValueError:
        return None
    if not 0 < werte[0] < werte[1] or (len(werte) == 5 and not (0 < werte[2] < werte[3] and werte[4] > 0)):
        return None
    return tuple(werte)


def ende_vorschub(p, vorschuebe, grenzen):
    """Vorschub für eingesparte gemeinsame Schnitte: Klasse des Endes aus der Konturliste (gerades Ende zuerst, nur
    gerade Enden werden geteilt); ohne Enden in der Konturliste Vorschub groß. vorschuebe = (groß, mittel, klein)."""
    h, i_, j = vorschuebe
    enden = {a: g for a, g, _ in konturen_lesen(p.get("konturen"), True) if a}
    if not enden:
        return h
    seite = "A" if p.get("a_gerade") == "ja" or "E" not in enden else "E" if p.get("b_gerade") == "ja" else "A"
    c = kontur_klasse(enden.get(seite, next(iter(enden.values()))), grenzen_lesen(p.get("kontur_grenzen")) or grenzen)
    return (j, i_, h)[c]


def konturklassen(liste, grenzen):
    """Innenkonturen [(Hüllmaß, Schnittweg)] einteilen (kontur_klasse): klein ≤ klein bis < mittel ≤ mittel bis <
    groß, mit Wandstärke in der Regel (kontur_regel) zusätzlich nach Hüllmaß ÷ Wandstärke, die strengere Klasse gilt.
    Ergebnis: Felder klein_n, klein_mm, mittel_n, mittel_mm, gross_n, gross_mm (mm auf 0,1 gerundet)."""
    kl = [[0, 0.0], [0, 0.0], [0, 0.0]]
    for groesse, laenge in liste:
        c = kontur_klasse(groesse, grenzen)
        kl[c][0] += 1
        kl[c][1] += laenge
    out = {}
    for name, (n, lg) in zip(("klein", "mittel", "gross"), kl):
        out[f"{name}_n"], out[f"{name}_mm"] = n, round(lg, 1)
    return out


def klassen_text(p):
    """Konturklassen einer Position als Text: 'groß 2 × 300,5 mm, mittel 4 × 125,6 mm, klein 10 × 324,0 mm'
    (Bericht beim Einlesen von Programmen, Patrick 24.11.2026: „groß mittel klein anzeigen“)."""
    teile = [f"{name} {int(_n(p.get(f'{feld}_n')))} × {zahl(_n(p.get(f'{feld}_mm')), 1)} mm"
             for name, feld in (("groß", "gross"), ("mittel", "mittel"), ("klein", "klein"))
             if _n(p.get(f"{feld}_n"))]
    return ", ".join(teile) or "keine Innenkonturen"


def konturklassen_neu(p, m, wand=None):
    """Neue Einteilung einer Position, deren Konturliste mit einer anderen Regel eingeteilt wurde als der aktuellen
    (Grenzen und Faktoren der Maschine, Wandstärke des Profils): dict mit den Klassenfeldern und kontur_grenzen,
    sonst None (keine Konturliste oder Regel gleich)."""
    if _leer(p.get("konturen")) or kein_laserteil(p):
        return None
    grenzen = kontur_regel(m, wand)
    if p.get("kontur_grenzen") == grenzen_text(grenzen):
        return None
    return dict(konturklassen(konturen_lesen(p["konturen"]), grenzen), kontur_grenzen=grenzen_text(grenzen))


def gross_rest(p):
    """Schneidweg mit Vorschub groß [mm]: Schneidweg − Konturen klein und mittel, nie unter 0 (große Konturen,
    Anfangs-/Endschnitt ohne Klasse und von Hand ergänzter Schneidweg)."""
    return max(0.0, _n(p.get("schneidweg")) - _n(p.get("klein_mm")) - _n(p.get("mittel_mm")))


def konturen_pruefen(p, wand=None):
    """Widerspruch zwischen Konturklassen und Schneidweg bzw. Innenkonturen oder eine Innenkontur kleiner als
    0,7 × Wandstärke (Text) oder None."""
    km = _n(p.get("klein_mm")) + _n(p.get("mittel_mm"))
    gelasert = set()        # in 'Bohrungen prüfen' abgelehnt oder 'Ø schneiden': der Laser schneidet sie bewusst
    if not _leer(p.get("bohrbild")):
        from . import bohrbild
        gelasert = bohrbild.gelasert(bohrbild.lesen(p["bohrbild"]))
    if isinstance(wand, (int, float)) and wand > 0 and any(
            not a and MARKIERLOCH < round(g, 2) < round(KONTUR_MIN_WAND * wand, 2) and round(g, 1) not in gelasert
            for a, g, _ in konturen_lesen(p.get("konturen"), True)):
        return KONTUR_ZU_KLEIN
    if km <= 0 and _n(p.get("gross_mm")) <= 0:
        return None
    if not _leer(p.get("schneidweg")) and km > _n(p["schneidweg"]) + KONTUR_TOL:
        return "Konturen klein + mittel länger als Schneidweg"
    summe = km + _n(p.get("gross_mm"))
    if not _leer(p.get("innen")) and summe > _n(p["innen"]) + _n(p.get("a_schnitt")) + _n(p.get("b_schnitt")) \
            + KONTUR_TOL:
        return "Konturklassen länger als Innenkonturen + Anfangs-/Endschnitt"
    return None


# Einstiche je Anfangs- bzw. Endschnitt (Patrick 20.10.2026): Träger und U-Profil werden von 4 Seiten, das T-Profil
# von 2 Seiten angeschnitten; alle anderen Profile 1. Der STEP-Import zählt sie in die Einstiche der Position, ein
# gemeinsamer Schnitt spart sie alle.
EINSTICHE_ENDE = {"I-/H-Träger": 4, "U-Profil": 4, "T-Profil": 2}


def einstiche_ende(form):
    return EINSTICHE_ENDE.get(form, 1)


def schneidzeit(p, kopf, wand, tabellen, k=None):
    """Berechnete Schneidzeit je Teil [s] aus Schneidweg, Konturklassen, Gravur und Einstichen (ohne Einsparung
    gemeinsamer Schnitte und ohne Zusatzzeiten). Ergebnis: (Schneiddaten-Zeile, (Vorschub groß, mittel, klein,
    Gravur, Einstechzeit), Zeit oder None ohne Schneiddaten)."""
    t = _schneidzeit_teile(p, kopf, wand, tabellen, k)
    return t["sd"], t["vorschuebe"], sum(t["anteile"].values()) if t["anteile"] else None


# Mengenläufe teilen Schnittzeiten (Master-Auftrag Rechenkern 2.0, 24.11.2026): Die Staffeln rechnen jede Stufe wie
# ein eigenes Angebot (rechnen.kalkulation je Stufe). Die Positionen der Stufen unterscheiden sich in der Stückzahl
# (stueck, abruf_basis), die die Schnittzeit nicht liest (geprüft: tests/test_rechenkern_2411.py verfolgt jeden
# Feldzugriff von _schneidzeit_teile_rechnen über alle Regressions- und Testangebote). Innerhalb von
# schnittzeiten_teilen() gilt deshalb eine Schnittzeit für alle Stufen mit sonst gleicher Position, gleichem Kopf,
# gleicher Wand und denselben Stammdaten-Objekten – gleiche Rechnung, gleiche Zahl (bitgleich).
SCHNITTZEIT_OHNE_MENGE = ("stueck", "abruf_basis")
SCHNITTZEITEN_TEILEN = True     # False = jede Stufe rechnet ihre Schnittzeiten selbst (wie bis 0.9.469)


@contextlib.contextmanager
def schnittzeiten_teilen():
    """Schnittzeiten je Position für alle Rechnungen im with-Block einmal (je Faden; verschachtelt: der äußere gilt)."""
    if not SCHNITTZEITEN_TEILEN or getattr(_MERKER, "teilen", None) is not None:
        yield
        return
    _MERKER.teilen, _MERKER.teilen_halten = {}, []
    try:
        yield
    finally:
        _MERKER.teilen = _MERKER.teilen_halten = None


def _schneidzeit_teile(p, kopf, wand, tabellen, k):
    """Schneiddaten, wirksame Vorschübe (Schnittqualität, dicke Wand: zeit_zusatz.vorschuebe), 3D, Enden, Zeit je
    Kontur und Zeitanteile einer Position. Im Merker je Eingabe einmal (Stabilitäts-Auftrag 18.11.2026, D2:
    Positionstabelle und Kalkulation rechneten sie im selben Neuladen doppelt); jeder Aufrufer bekommt eine Kopie."""
    teilen = getattr(_MERKER, "teilen", None)
    if teilen is not None and type(p) is dict and type(kopf) is dict:
        try:
            # Kopf ohne die Felder, die die Schnittzeit nicht liest (wie der Angebots-Cache, KOPF_OHNE_SCHNITTZEIT;
            # das Ergebnis darin ist bei großen Angeboten sehr lang)
            s = (repr({n: w for n, w in p.items() if n not in SCHNITTZEIT_OHNE_MENGE}),
                 repr({n: w for n, w in kopf.items() if n not in KOPF_OHNE_SCHNITTZEIT}), repr(wand),
                 id(tabellen), id(k))
        except Exception:       # noqa: BLE001 – ohne Schlüssel wie ohne Teilen
            s = None
        if s is not None and " at 0x" not in s[0] and " at 0x" not in s[1]:
            v = teilen.get(s)
            diagnose.merker_zaehlen("Schnittzeit je Stufe", v is not None)
            if v is None:
                v = teilen[s] = _schneidzeit_teile_einzeln(p, kopf, wand, tabellen, k)
                _MERKER.teilen_halten.append((tabellen, k))
            return kopie(v)
    return _schneidzeit_teile_einzeln(p, kopf, wand, tabellen, k)


def _schneidzeit_teile_einzeln(p, kopf, wand, tabellen, k):
    if getattr(_MERKER, "werte", None) is None:
        return _schneidzeit_teile_rechnen(p, kopf, wand, tabellen, k)
    # Schlüssel nach Inhalt von Position und Kopf: die Kalkulation rechnet mit Kopien der Positionen (Konturklassen
    # der Maschine), die Positionstabelle mit den Originalen. Stammdaten sind im Merker dasselbe Objekt.
    try:
        inhalt = (repr(p), _gemerkt(("repr", id(kopf)), kopf, lambda: repr(kopf)))
    except Exception:           # noqa: BLE001 – ohne Schlüssel wie ohne Merker
        inhalt = None
    # Objekt ohne Inhalts-Darstellung? Beim Kopf (mit Ergebnis oft sehr lang) je Rechenlauf nur einmal suchen
    # (Systemcheck 19.11.2026: die Suche im ganzen Kopftext je Position kostete 1 ms je Aufruf)
    if inhalt is None or " at 0x" in inhalt[0] or \
            _gemerkt(("repr_kopf_adresse", id(kopf)), kopf, lambda: " at 0x" in inhalt[1]):
        return _schneidzeit_teile_rechnen(p, kopf, wand, tabellen, k)
    return kopie(_gemerkt(("schneidzeit_teile", inhalt, wand, id(tabellen), id(k)), (tabellen, k),
                          lambda: _schneidzeit_teile_dauer(p, kopf, wand, tabellen, k, inhalt)))


# Angebots-Cache (Patrick 19.11.2026): Schnittzeiten je Position über den Programmstart hinaus, in der Datei des
# Angebots. Der Schlüssel enthält Position und Kopf (Inhalt), die Wand und alle Stammdaten außer den Materialpreisen
# (Preisliste, Tonnenpreis, Teuerung): die Schnittzeit liest sie nicht, eine Preisänderung rechnet sie darum nicht neu.
PREISFELDER_WERKSTOFF = ("tonnenpreis", "teuerung_art", "teuerung_stand", "teuerung_wert")
# Kopffelder, die sich beim Bearbeiten oft ändern und die die Schnittzeit nicht liest (sie liest maschine und für
# Gravur-Platzhalter nummer, kunde, datum): ihre Änderung rechnet die Schnittzeiten nicht neu.
# C-2026-009 Phase 2 (Patrick 11.12.2026, B-02): auch die kaufmännischen Felder, die Staffelpreise, PDF (Preisbasis,
# Versandeintrag) und Kopfeingaben schreiben – nachgewiesen mit der Zugriffs-Spur (tests/test_rechenkern_2411.py) und
# tests/test_angebots_cache.py (andere Werte, gleiche Zeit). Vorher rechnete danach jede Schnittzeit neu.
KOPF_OHNE_SCHNITTZEIT = ("ergebnis", "geaendert", "stand", "optimiert_am", "optimiert_erstmals", "optimiert_hand",
                         "vk_am", "vk_netto", "vk_gewinn", "vorgang", "freigabe", "bearbeiter", "id",
                         "staffelpreise", "versand", "preisbasis", "angebotsaufschlag", "rabatt", "skonto", "skonto_tage",
                         "zahlungsziel", "eilzuschlag", "mindestwert", "mindestpreis_anwenden", "gewinn",
                         "gewinn_material", "bemerkung", "projekt", "kundenreferenz", "lieferzeit_art",
                         "lieferzeit_wert", "lieferzeit_zusatz")
# Datenbank-Nummern, die je PC verschieden sind und die die Schnittzeit nicht liest (geprüft mit allen 20
# Regressionsangeboten, tests/test_angebots_cache.py): ohne sie passt der Schlüssel auch auf dem PC eines Kollegen,
# der das Angebot über den gemeinsamen Ordner hat (Angebots-Cache teilen, Patrick 19.11.2026).
POS_OHNE_SCHNITTZEIT = ("id", "angebot_id")


def stamm_pruefsumme(k, tabellen, ohne_preise=False):
    """Prüfsumme über den Inhalt der Stammdaten (Kontext und Tabellen), ohne_preise ohne Materialpreise."""
    tab = sorted((n, w) for n, w in (tabellen or {}).items() if not (ohne_preise and n == "preise"))
    if ohne_preise:             # Schnittzeiten: Einstellungen nur dieses Arbeitsplatzes (Kürzel, Ordner, Ansicht …) liest
        from .teilen import LOKAL   # sie nicht – ohne sie passt der Schlüssel auch auf dem PC eines Kollegen
        tab = [(n, {e: v for e, v in w.items() if e not in LOKAL} if n == "einstellungen" and isinstance(w, dict)
                else w) for n, w in tab]
    if ohne_preise and k is not None and hasattr(k, "werkstoffe"):
        kk = copy.copy(k)
        kk.werkstoffe = {n: {f: v for f, v in z.items() if f not in PREISFELDER_WERKSTOFF} if isinstance(z, dict)
                         else z for n, z in k.werkstoffe.items()}
    else:
        kk = k
    text = repr((kk, tab))
    return None if " at 0x" in text else dauermerker.pruefsumme(text)


def _schneidzeit_teile_dauer(p, kopf, wand, tabellen, k, inhalt):
    aid = kopf.get("id") if isinstance(kopf, dict) else None
    if aid is None:
        return _schneidzeit_teile_rechnen(p, kopf, wand, tabellen, k)
    stamm = _gemerkt(("stamm_pruefsumme_ohne_preise", id(k), id(tabellen)), (k, tabellen),
                     lambda: stamm_pruefsumme(k, tabellen, ohne_preise=True))
    if stamm is None:
        return _schneidzeit_teile_rechnen(p, kopf, wand, tabellen, k)
    kopf_text = _gemerkt(("repr_kopf_schnittzeit", id(kopf)), kopf,
                         lambda: repr({n: w for n, w in kopf.items() if n not in KOPF_OHNE_SCHNITTZEIT}))
    pos_text = repr({n: w for n, w in p.items() if n not in POS_OHNE_SCHNITTZEIT}) if isinstance(p, dict) else inhalt[0]
    s = dauermerker.schluessel("schneidzeit_teile", dauermerker.pruefsumme(pos_text),
                               dauermerker.pruefsumme(kopf_text), repr(wand), stamm)
    return dauermerker.gemerkt("Schnittzeiten je Position", s,
                               lambda: _schneidzeit_teile_rechnen(p, kopf, wand, tabellen, k), aid,
                               pruefen=lambda w: type(w) is dict and "anteile" in w)


def _schneidzeit_teile_rechnen(p, kopf, wand, tabellen, k):
    sd = schneiddaten(kopf.get("maschine"), p.get("werkstoff_id"), _n(wand), tabellen,
                      kategorie(p.get("werkstoff_id"), k) if k else None, werkstoff_schneiden(p, k))
    if sd and sd.get("wand_bis"):
        h = _n(sd.get("vorschub_gross"))
        i_ = _n(sd.get("vorschub_mittel")) or h
        j = _n(sd.get("vorschub_klein")) or i_
        kv = _n(sd.get("vorschub_gravur")) or h
        l = _n(sd.get("einstechzeit"))
    else:
        h = i_ = j = kv = l = None
    m = maschine(kopf, k) if k else None
    pr = k.profile.get(p.get("profil_id")) if k else None
    if sd and sd.get("wand_bis"):       # E1 (16.11.2026): Einstechzeit berechnet, wenn die Maschine es kann
        l = einstechen.zeit(m, wand, kategorie(p.get("werkstoff_id"), k) if k else sd.get("kategorie"), l)
    v, f_ecke = zeit_zusatz.vorschuebe((h, i_, j, kv, l), p, m, pr, wand, (sd or {}).get("gas"))
    if laserzeit_berechnet(tabellen) and m:
        # Phase 5 (Patrick 16.11.2026): Vorschub nie zu 100 % (Puffer) und Dynamik nach Stangengewicht
        bahn = bool(dynamik.schneid_beschleunigung(m, wand, (sd or {}).get("gas"))) and bool(zeit_zusatz._lagen(p))
        v = zeit_zusatz.vorschub_puffer(v, m, bahn)
        m = dynamik.mit_last(m, dynamik.stange_mittel_kg(p, m, k), pr)
    d3 = zeit_3d(p, kopf, wand, tabellen, k, v)
    ez = zeit_enden(p, kopf, sd, tabellen, k, v[0], v)
    ta = anfahrzeit(kopf, k)
    gas = (sd or {}).get("gas")
    zeit_ecke = (sd or {}).get("zeit_ecke")
    # Dynamik der Maschine statt fester Zeiten (dynamik.py, Patrick 12.11.2026): Eckzeit aus Vorschub ÷ Beschleunigung
    a_ecke = dynamik.schneid_beschleunigung(m, wand, gas)
    m_extra = m
    neu = laserzeit_berechnet(tabellen)
    if neu and v[0] and (a_ecke or dynamik.aktiv_drehen(m)):
        # Phase 2 E2 (16.11.2026): Radius/Ecke aus Bogen, Querbeschleunigung und Drehen um 90° statt fester Eckzeit,
        # an den Enden und an Innenkonturen über die Kante (Kastenprofile, auch ohne Schalter kanten_innen)
        te = dynamik.radius_s(v[0], radius_profil(pr), a_ecke, m)
        if ez:
            n_e = ez["n_ecken"]
            ez = dict(ez, ecken=2 * n_e * te, je_ende=ez["je_ende"] + n_e * (te - _n(zeit_ecke)))
        zeit_ecke, f_ecke = te, 1.0
        m_extra = dict(m or {}, kanten_innen="ja")
    elif a_ecke and v[0]:
        te = dynamik.ecke_s(v[0], a_ecke)
        if ez:
            n_e = ez["n_ecken"]
            ez = dict(ez, ecken=2 * n_e * te, je_ende=ez["je_ende"] + n_e * (te - _n(zeit_ecke)))
        zeit_ecke, f_ecke = te, 1.0
    extra = zeit_zusatz.anteile(p, m_extra, k, wand, v, ta, konturen_anzahl(p), gas, zeit_ecke, f_ecke,
                                (tabellen or {}).get("einstellungen"))
    if neu and a_ecke and v[0]:     # Phase 2 E3: kleine Konturen und Ecken der Innenkonturen aus der Beschleunigung
        regel = kontur_regel(m, wand)
        extra["ecken_innen"] += dynamik.kontur_dyn_s(zeit_zusatz._lagen(p), v[:3], lambda hk: kontur_klasse(hk, regel),
                                                     a_ecke, bahn=True)
    extra["gravur_artikel"] = gravur_artikel(p, kopf)
    # Leerwege und Drehen zwischen den Konturen; Phase 5: mit Kopfweg (heben bei langen Wegen und über die Kante)
    kopfweg = neu and dynamik.kopfweg_aktiv(m)
    from .schneidfolge import regel as sf_regel
    vz = dynamik.verfahrzeit(m, zeit_zusatz._lagen(p), _n(p.get("laenge")), pr if kopfweg else None,
                             sf_regel((tabellen or {}).get("einstellungen"))["ueberfahren"])
    if vz is not None:
        extra.update(anfahren_dyn=vz, tilt=0.0, drehen=0.0 if dynamik.aktiv_drehen(m) else extra["drehen"])
    if vz is not None and neu and not kopfweg:      # Phase 3 E4: Kopf heben und senken je Einstich
        hub = zeit_zusatz.hub_s(m)
        if hub:
            extra["anfahren_dyn"] += hub * _n(p.get("einstiche"))
    neben = nebenzeit(kopf, k, p, laenge_verfahren=vz is not None and _n(p.get("laenge")) > 0,
                      einst=(tabellen or {}).get("einstellungen"))
    anteile = baustein_faktoren_anwenden(zeitanteile(p, v, d3["mehr"] if d3 else 0, ez, ta, neben,
                                                     extra, f_ecke), m,
                                         kategorie(p.get("werkstoff_id"), k) if k else (sd or {}).get("kategorie"))
    return dict(sd=sd, vorschuebe=v, d3=d3, ez=ez, ta=ta, anteile=anteile, f_ecke=f_ecke, dyn=vz is not None,
                einstiche_abfall=_n(extra.get("einstiche_abfall")))


ZEITANTEILE = ("gross", "mittel", "klein", "gravur", "gravur_anbau", "einstiche", "anfahren", "d3", "ecken", "doppel",
               "neben", "drehen", "messen", "anfahrweg", "abfall", "entnahme")
OHNE_GAS = ("anfahren", "neben", "drehen", "messen", "entnahme")      # Zeitanteile ohne Schneidgas
# Phase 4 E7: Zeitbausteine der Kalibrierung mit Ist-Zeiten; je Baustein ein Maschinenfeld faktor_<Baustein>
BAUSTEINE = {"schneiden": ("gross", "mittel", "klein", "gravur", "gravur_anbau", "d3", "doppel", "abfall"),
             "einstechen": ("einstiche",), "ecken": ("ecken",), "bewegen": ("anfahren", "drehen", "anfahrweg"),
             "neben": ("neben", "messen", "entnahme")}
BAUSTEIN_TEXT = {"schneiden": "Schneiden", "einstechen": "Einstechen", "ecken": "Ecken und Radien",
                 "bewegen": "Verfahren und Drehen", "neben": "Nebenzeit und Messen"}
BAUSTEIN_VON = {n: b for b, namen in BAUSTEINE.items() for n in namen}


def baustein_faktoren(m, kat=None):
    """Faktoren je Zeitbaustein der Maschine (Felder faktor_<Baustein>, leer oder 0 = 1); mit Werkstoffgruppe kat
    (Phase 7) × Faktor der Gruppe (Felder faktor_<Baustein>_<es|alu|bunt>, leer = 1)."""
    g = baustein_faktoren_gruppe(m, kat)
    return {b: (_n((m or {}).get(f"faktor_{b}")) or 1.0) * g[b] for b in BAUSTEINE}


def baustein_faktoren_gruppe(m, kat):
    """Nur die Faktoren der Werkstoffgruppe (Phase 7), {Baustein: Faktor}; Stahl/ohne Gruppe alle 1."""
    from .stammdaten import KATEGORIE_KURZ
    kurz = KATEGORIE_KURZ.get(kat or "")
    return {b: (_n((m or {}).get(f"faktor_{b}_{kurz}")) or 1.0) if kurz else 1.0 for b in BAUSTEINE}


def baustein_faktoren_anwenden(anteile, m, kat=None):
    """Zeitanteile × Faktor ihres Bausteins (unverändert, solange alle Faktoren 1 sind)."""
    f = baustein_faktoren(m, kat)
    if anteile is None or all(x == 1.0 for x in f.values()):
        return anteile
    return {n: w * f[BAUSTEIN_VON[n]] if n in BAUSTEIN_VON else w for n, w in anteile.items()}


def bausteine(z):
    """Zeit je Baustein [s] einer Kalkulationszeile (aus den Zeitanteilen zeit_<Anteil>, ohne Faktor Laserzeit)."""
    return {b: sum(_n(z.get(f"zeit_{n}")) for n in namen if n != "gravur_anbau")     # zeit_gravur enthält sie
            for b, namen in BAUSTEINE.items()}


def nebenzeit(kopf, k, p=None, laenge_verfahren=False, einst=None):
    """Nebenzeit je Teil [s] der Maschine des Angebots (Maschinenfeld 'zeit_teil': Ausschieben, Abtrennen, Entnehmen;
    Plan „Kalkulation und Berechnung verbessern“ A1, Patrick 29.10.2026); leer = 0. Mit 'Entladen je Teil' und
    Dynamik X berechnet (Phase 3 E5): Ausschieben um die Teillänge + Entladen; laenge_verfahren: die Teillänge steht
    schon in den Leerwegen (Bewegung), nicht doppelt."""
    m = maschine(kopf, k) if k else None
    b = zeit_zusatz.nebenzeit_s(m, p, k, laenge_verfahren, einst) if p is not None else None
    return b if b is not None else _n((m or {}).get("zeit_teil"))


GAS_FELD = {"N₂": "gas_n2", "O₂": "gas_o2", LUFT: "gas_luft"}


def gas_satz(m, gas):
    """Schneidgas-Zuschlag [€/h Laserzeit] der Maschinenzeile m (Zeitbasis) für das Gas der Schneiddaten (Plan
    „Kalkulation und Berechnung verbessern“ B1, Patrick 29.10.2026); leer bzw. ohne Gas = 0."""
    return _n((m or {}).get(GAS_FELD.get(gas or ""))) if gas in GAS_FELD else 0.0


# Gasverbrauch aus Düse und Gasdruck (Patrick 29.10.2026 „Gasrechnung klingt auch gut“): Ausströmen aus einer runden
# Düse (Isentrope, ab dem kritischen Druckverhältnis kritisch = Schallgeschwindigkeit in der Düse); je Gas
# Isentropenexponent, spezifische Gaskonstante [J/(kg·K)] und Normdichte [kg/m³ bei 0 °C, 1,013 bar].
GAS_STOFF = {"N₂": (1.40, 296.8, 1.2506), "O₂": (1.395, 259.8, 1.429), LUFT: (1.40, 287.05, 1.293)}
GAS_PREIS = {"N₂": "gaspreis_n2", "O₂": "gaspreis_o2", LUFT: "gaspreis_luft"}
GAS_CD = 0.85               # Ausflusszahl einer Schneiddüse (Rand und Kanal), Feinabgleich mit dem Korrekturfaktor
GAS_T = 293.15              # Gastemperatur [K]
LUFTDRUCK = 1.013           # [bar]


def gas_verbrauch(duese, druck, gas, faktor=1.0):
    """Gasverbrauch [Norm-m³/h] beim Schneiden aus Düsendurchmesser [mm] und Gasdruck [bar Überdruck] für N₂ bzw. O₂
    × Korrekturfaktor; 0 ohne Düse, Druck oder bekanntes Gas. Beispiel N₂, Düse 2,0 mm, 15 bar: ≈ 28,6 m³/h."""
    if gas not in GAS_STOFF or _n(duese) <= 0 or _n(druck) <= 0 or _n(faktor) <= 0:
        return 0.0
    kappa, r, rho = GAS_STOFF[gas]
    flaeche = math.pi * (_n(duese) / 1000) ** 2 / 4            # [m²]
    p0 = (_n(druck) + LUFTDRUCK) * 1e5                          # Ruhedruck vor der Düse [Pa]
    v = LUFTDRUCK * 1e5 / p0                                    # Druckverhältnis außen/innen
    kritisch = (2 / (kappa + 1)) ** (kappa / (kappa - 1))
    if v <= kritisch:
        psi = math.sqrt(kappa) * (2 / (kappa + 1)) ** ((kappa + 1) / (2 * (kappa - 1)))
    else:                   # niedriger Druck (O₂ meist unter 1 bar): unterkritisch
        psi = math.sqrt(2 * kappa / (kappa - 1) * (v ** (2 / kappa) - v ** ((kappa + 1) / kappa)))
    masse = GAS_CD * flaeche * p0 * psi / math.sqrt(r * GAS_T)  # [kg/s]
    return masse / rho * 3600 * _n(faktor)


def gas_kosten(sd, m, einstellungen, sekunden_gas, sekunden_laser):
    """(€ je Teil, m³ je Teil, m³/h) Schneidgas: mit Düse und Gasdruck der Schneiddaten und Gaspreis €/m³ (Einstellung)
    der Verbrauch × Zeit mit Gas (Schneiden, Einstechen, Ecken; ohne Anfahren und Nebenzeit), sonst der Zuschlag €/h
    der Maschine auf die ganze Laserzeit (gas_satz; m³ dann None). Stundensatz von Hand ohne 'Gas zusätzlich zum
    Stundensatz' = ja: kein Gas (steckt im Satz)."""
    from . import stundensatz
    if not stundensatz.gas_rechnen(m) or (einstellungen or {}).get("gas_rechnen") == "nein":
        return 0.0, None, None      # Satz von Hand enthält das Gas (Plan Stundensatz 2b); Schalter für alle aus
    gas = (sd or {}).get("gas")
    preis = _n((einstellungen or {}).get(GAS_PREIS.get(gas or "")))
    q = (gas_verbrauch((sd or {}).get("duese"), (sd or {}).get("gasdruck"), gas,
                       einstellung_wert(einstellungen, "gas_faktor")) if preis > 0 else 0.0)
    if q > 0:
        m3 = q * max(0.0, _n(sekunden_gas)) / 3600
        return m3 * preis, m3, q
    return _n(sekunden_laser) / 3600 * gas_satz(m, gas), None, None


def anfahrzeit(kopf, k):
    """Zeit je Kontur für Anfahren und Drehen [s] der Maschine des Angebots (Maschinenfeld 'zeit_kontur', Patrick
    29.10.2026 S3); leer = 0. Gilt je Einstich (jede Kontur und jedes Ende wird einmal angefahren)."""
    m = maschine(kopf, k) if k else None
    return _n((m or {}).get("zeit_kontur"))


def zeitanteile(p, vorschuebe, mehr_3d=0, enden=None, anfahr=0.0, neben=0.0, extra=None, f_ecke=1.0):
    """Schneidzeit je Teil [s] aufgeteilt: {gross (große Konturen und Rest des Schneidwegs), mittel, klein, gravur
    (ohne Anbauteile), gravur_anbau (Gravur der Anbauteile), einstiche, d3 (Mehrzeit der 3D-Bearbeitung gegenüber
    demselben Weg in 2D, zeit_3d), ecken und doppel (Eckzeit und Mehrzeit der Doppellage im Anfangs- und Endschnitt,
    zeit_enden), anfahren (Einstiche × Zeit je Kontur für Anfahren/Drehen, anfahr, abzüglich Active Tilt), neben
    (Nebenzeit je Teil), drehen, messen, anfahrweg, abfall, entnahme (zeit_zusatz.anteile, Plan ArTube-Unterlagen)};
    None ohne Vorschub groß. f_ecke: Faktor der Eckzeit (dicke Wand mit N₂).
    vorschuebe = (groß, mittel, klein, Gravur, Einstechzeit) wie schneidzeit."""
    h, i_, j, kv, l = vorschuebe
    if not h:
        return None
    x = extra or {}
    try:
        return dict(gross=60 * gross_rest(p) / h, mittel=60 * _n(p.get("mittel_mm")) / i_,
                    klein=60 * _n(p.get("klein_mm")) / j, gravur=60 * (_n(p.get("gravur")) - gravur_anbau(p) + (_n(x["gravur_artikel"]) if "gravur_artikel" in x
                                                                              else gravur_artikel(p))) / kv,
                    gravur_anbau=60 * gravur_anbau(p) / kv,
                    einstiche=max(0.0, _n(p.get("einstiche")) * _n(l) - _n(x.get("einstich_frei")))
                    + _n(x.get("einstich_abfall")),
                    anfahren=(_n(x["anfahren_dyn"]) if x.get("anfahren_dyn") is not None else
                              max(0.0, _n(p.get("einstiche")) * _n(anfahr) - _n(x.get("tilt")))),
                    d3=_n(mehr_3d),
                    ecken=_n((enden or {}).get("ecken")) * _n(f_ecke) + _n(x.get("ecken_innen")),
                    doppel=_n((enden or {}).get("doppel")),
                    neben=_n(neben), **{n: _n(x.get(n)) for n in ("drehen", "messen", "anfahrweg", "abfall",
                                                                   "entnahme")})
    except ZeroDivisionError:
        return None


SONDERFORMEN = (rp_profile.FORM, "Sonderprofil")      # Maschine: spannbar, Rüstzuschlag (F7 a)


def sonderprofil_pruefen(p, pr, m):
    """Einschränkungen der Maschine für RP- und Sonderprofile (Patrick 22.10.2026, F7 a und F8 a): nicht spannbar
    (Maschinenfeld 'RP-/Sonderprofile spannbar' = nein) oder Innenkonturen an einem RP-Profil, dessen Anschlag weiter
    übersteht als der Mindestabstand der Düse (die Düse kommt unter dem Anschlag schlecht an die Wand). Text oder
    None."""
    if not pr or not m or pr.get("form") not in SONDERFORMEN:
        return None
    if m.get("sonder_spannbar") == "nein":
        return f"Maschine prüfen: {m.get('maschinen_id')} spannt keine RP-/Sonderprofile"
    duese = _n(m.get("duese_min"))
    e = rp_profile.daten(p.get("profil_id")) if pr.get("form") == rp_profile.FORM else None
    if duese > 0 and e and _n(e.get("doppellage")) > duese and (_n(p.get("innen")) > 0 or konturen_anzahl(p)):
        return (f"Innenkonturen unter dem Anschlag prüfen (Anschlag {zahl(_n(e['doppellage']), 1)} mm, Düse min. "
                f"{zahl(duese, 1)} mm)")
    return None
ECKEN_ENDE = {"Quadratrohr": 4, "Rechteckrohr": 4}      # RP-Profile: Ecken ihrer Kontur (rp_profile)


def ecken_ende(pr):
    """Ecken je Anfangs- bzw. Endschnitt (Eckzeit, Patrick 22.10.2026 F4 b): RP-Profil aus der Kontur, Quadrat- und
    Rechteckrohr 4, alle anderen 0 (Rundrohr ohne Ecke, offene Profile noch ohne)."""
    if not pr:
        return 0
    if pr.get("form") == rp_profile.FORM:
        e = rp_profile.daten(pr.get("profil_id"))
        return int(e.get("ecken") or 0) if e else 0
    return ECKEN_ENDE.get(pr.get("form"), 0)


def zeit_enden(p, kopf, sd, tabellen, k, h, v=None):
    """Zuschläge im Anfangs- und Endschnitt je Teil (Patrick 22.10.2026, RP-Profile F4 b und F10 a): Ecken × 'Zeit je
    Ecke' der Schneiddaten, und beim RP-Profil der Schnitt durch den Anschlag (Doppellage 2 × Wand) mit den Schneid-
    daten der doppelten Wand statt der einfachen (Mehrzeit = Länge × (1 / Vorschub doppelt − 1 / Vorschub einfach)).
    Ergebnis dict(ecken [s], doppel [s], n_ecken (je Ende), doppel_mm (beide Enden), je_ende (Zuschlag eines geraden
    Endes [s], für die Einsparung gemeinsamer Schnitte), fehlt (Text ohne Schneiddaten für die Doppellage)) oder None."""
    if not k or not h or _leer(p.get("profil_id")):
        return None
    pr = k.profile.get(p.get("profil_id"))
    if not pr:
        return None
    pr = dict(pr, profil_id=p.get("profil_id"))
    n = ecken_ende(pr)
    te = _n((sd or {}).get("zeit_ecke"))
    out = dict(ecken=2 * n * te, doppel=0.0, n_ecken=n, doppel_mm=0.0, je_ende=n * te, fehlt=None)
    e = rp_profile.daten(pr["profil_id"]) if pr.get("form") == rp_profile.FORM else None
    if e and _n(e.get("schnitt_doppel")) > 0:
        enden = [_n(p.get(f)) for f in ("a_schnitt", "b_schnitt")]
        mm = sum(rp_profile.doppel_anteil(e, x or None) for x in enden)
        sd2 = schneiddaten(kopf.get("maschine"), p.get("werkstoff_id"), 2 * _n(e.get("wand")), tabellen,
                           kategorie(p.get("werkstoff_id"), k), werkstoff_schneiden(p, k))
        v2 = _n((sd2 or {}).get("vorschub_gross"))
        out["doppel_mm"] = mm
        if not v2:
            out["fehlt"] = f"keine Schneiddaten für den Anschlag (Doppellage {zahl(2 * _n(e.get('wand')), 1)} mm)"
        elif v2 < h:
            out["doppel"] = 60 * mm * (1 / v2 - 1 / h)
            out["je_ende"] += 60 * _n(e.get("schnitt_doppel")) * (1 / v2 - 1 / h)
    lippe = halfen_lippen(p, pr)
    if not lippe and not (e and _n(e.get("schnitt_doppel")) > 0):
        wd = wanddicken(p, kopf, sd, tabellen, k, v or (h, h, h), pr)
        if wd:      # Patrick 03.12.2026: Vorschub und Einstich je Schnitt nach der Wanddicke aus der STEP
            out["doppel"] += wd["zeit"]
            out["doppel_mm"] += wd["mm"]
            out["je_ende"] += wd["je_ende"]
            out["wanddicke"] = wd
            if wd["fehlt"]:
                out["fehlt"] = wd["fehlt"]
    if lippe:       # Halfenschiene (Patrick 03.12.2026): Schnitte durch die dicken Lippen mit deren Schneiddaten
        je_ende, mm_k, n_k, dicke = lippe
        kat = kategorie(p.get("werkstoff_id"), k)
        sd2 = schneiddaten(kopf.get("maschine"), p.get("werkstoff_id"), dicke, tabellen, kat, werkstoff_schneiden(p, k))
        v2 = _n((sd2 or {}).get("vorschub_gross"))
        mm = 2 * je_ende + mm_k
        out["doppel_mm"] += mm
        if not v2:
            out["fehlt"] = f"keine Schneiddaten für die Lippen der Halfenschiene ({zahl(dicke, 1)} mm)"
        elif v2 < h:
            out["doppel"] += 60 * mm * (1 / v2 - 1 / h)
            out["je_ende"] += 60 * je_ende * (1 / v2 - 1 / h)
        if n_k and sd2:     # Ausschnitte in den Lippen: Einstechen durch die dicke Lippe
            m = maschine(kopf, k)
            wand = _n(pr.get("wand"))
            l1 = einstechen.zeit(m, wand, kat, _n((sd or {}).get("einstechzeit")))
            l2 = einstechen.zeit(m, dicke, kat, _n(sd2.get("einstechzeit")))
            out["doppel"] += n_k * max(0.0, _n(l2) - _n(l1))
    return out


WANDDICKE_SCHWELLE = 0.3   # mm Unterschied zur Wand der Schneiddaten, ab dem ein Abschnitt eigene Schneiddaten bekommt


def wanddicken(p, kopf, sd, tabellen, k, v, pr):
    """Laserzeit nach der echten Wanddicke je Schnitt (Patrick 03.12.2026, „Alle Empfehlungen“): die STEP-Messung
    liefert je Ende ein Dickenprofil ('dicken' = {Dicke: Anteil der Schnittlänge}) und je Kontur die Materialdicke an
    der Kontur ('dicke'). Jeder Abschnitt, dessen Dicke um mehr als WANDDICKE_SCHWELLE von der Wand der Schneiddaten
    (wand_schneiden = größte Wand) abweicht, läuft mit dem Vorschub und der Einstechzeit seiner Dicke: dickere Stellen
    langsamer, dünnere schneller (F1a). Vorschub der Klasse × (Tabellenwert Wand ÷ Tabellenwert Dicke), so bleiben
    Puffer und Dynamik wie beim Rest. 3D-Schnitte rechnet zeit_3d (dort Dicke ÷ cos Winkel), RP-Anschlag und
    Halfen-Lippen ihre eigenen Regeln. Positionen ohne gemessene Dicke (alte Angebote, F2a) bleiben unverändert.
    Ergebnis dict(zeit [s] (+ langsamer, − schneller), mm (Schnittlänge mit anderer Dicke), je_ende [s] (Anteil eines
    geraden Endes), einstiche, fehlt) oder None."""
    from . import schneidweg
    if not sd or not pr or not p.get("technik"):
        return None
    t = schneidweg.lesen(p.get("technik"))

    def gilt(e):    # Dicke nur auf dem gemessenen Querschnitt (Profil von Hand geändert: wie ohne Messung)
        return not (e.get("messprofil") and schneidweg.anderes_profil(e, pr))

    t = dict(t, a=t["a"] if gilt(t.get("a") or {}) else {}, b=t["b"] if gilt(t.get("b") or {}) else {},
             konturen=[e for e in t.get("konturen") or [] if gilt(e)])
    if not any(isinstance((t.get(s) or {}).get("dicken"), dict) for s in ("a", "b")) and \
            not any(_n(e.get("dicke")) > 0 for e in t.get("konturen") or []):
        return None
    wand = _n(wand_schneiden(pr))
    if wand <= 0:
        return None
    m = maschine(kopf, k)
    mit_3d = dreid.aktiv(p) and dreid.kann_3d(m)
    kat = kategorie(p.get("werkstoff_id"), k)
    roh = [_n(sd.get(f)) for f in ("vorschub_klein", "vorschub_mittel", "vorschub_gross")]
    roh = [roh[0] or roh[1] or roh[2], roh[1] or roh[2], roh[2]]
    l0 = _n(einstechen.zeit(m, wand, kat, _n(sd.get("einstechzeit"))))
    cache = {}

    def daten(d):
        if d not in cache:
            s2 = schneiddaten(kopf.get("maschine"), p.get("werkstoff_id"), d, tabellen, kat, werkstoff_schneiden(p, k))
            if not (s2 and _n(s2.get("vorschub_gross"))):
                cache[d] = None
            else:
                r = [_n(s2.get(f)) for f in ("vorschub_klein", "vorschub_mittel", "vorschub_gross")]
                r = [r[0] or r[1] or r[2], r[1] or r[2], r[2]]
                cache[d] = (r, _n(einstechen.zeit(m, d, kat, _n(s2.get("einstechzeit")))))
        return cache[d]

    out = dict(zeit=0.0, mm=0.0, je_ende=0.0, einstiche=0, fehlt=None)

    def mehr(lg, c, d, melden=True):
        if abs(d - wand) <= WANDDICKE_SCHWELLE or not roh[c]:
            return 0.0, None
        x = daten(round(d, 1))
        if not x:
            if melden:      # schmale Stellen (Walzradius am Träger, < 5 % des Endes) ohne Meldung mit der Wand
                out["fehlt"] = f"keine Schneiddaten für die Wanddicke {zahl(d, 1)} mm"
            return 0.0, None
        vb = _n((v[2], v[1], v[0])[c]) or _n(v[0])
        if not vb:
            return 0.0, None
        vd = vb * x[0][c] / roh[c]
        return 60 * lg * (1 / vd - 1 / vb), x[1] - l0

    for s in ("a", "b"):
        e = t.get(s) or {}
        dk = e.get("dicken")
        if not isinstance(dk, dict) or _n(e.get("gemessen")) <= 0 or (mit_3d and e.get("d3")):
            continue
        zs = 0.0
        for d, anteil in dk.items():
            try:
                d, anteil = float(d), float(anteil)
            except (TypeError, ValueError):
                continue
            z, _ = mehr(_n(e["gemessen"]) * anteil, 2, d, anteil >= 0.05)
            if z:
                zs += z
                out["mm"] += _n(e["gemessen"]) * anteil
        out["zeit"] += zs
        out["je_ende"] += zs / 2      # Mittel beider Enden (Einsparung gemeinsamer Schnitte)
    regel = kontur_regel(m, wand)
    for e in t.get("konturen") or []:
        d = _n(e.get("dicke"))
        if d <= 0 or e.get("art") == "Gravur" or (mit_3d and e.get("d3")):
            continue
        try:
            lg, hk, n = schneidweg.kontur(e)
        except ValueError:
            continue
        c = 2 if hk is None else kontur_klasse(hk, regel)
        z, dl = mehr(lg * n, c, d)
        if z or dl:
            out["zeit"] += z + n * _n(dl)
            out["mm"] += lg * n
            out["einstiche"] += n
    if not out["mm"] and not out["fehlt"]:
        return None
    return out


HALFEN_LIPPE_ZONE = 0.25    # Kontur im äußeren Viertel einer Flanke an der Schlitzseite: liegt in der Lippe


def halfen_lippen(p, pr):
    """Halfenschiene (Profil-ID „Halfenschiene 40/22“, normprofile.HALFEN): (Lippenschnitt je Ende [mm] = Breite −
    Schlitz, Schnittlänge der Konturen in den Lippen [mm], Anzahl dieser Konturen, Lippendicke [mm]) oder None.
    Lippendicke = größte gemessene Wand des Profils (wand_max), sonst 2 × Wand. Konturen in den Lippen: auf einer
    Flanke an der offenen Seite (Flansch oben q < 0, Flansch unten q > 0, skizze.Querschnitt), mindestens ein
    Viertel der Flankenhöhe von der Mitte (z. B. Ø24 über den Schlitz)."""
    from . import normprofile, schneidweg as sw
    pid = str((pr or {}).get("profil_id") or p.get("profil_id") or "")
    if not pid.startswith(normprofile.HALFEN_NAME) or (pr or {}).get("form") != "C-Profil":
        return None
    typ = normprofile.HALFEN.get(pid[len(normprofile.HALFEN_NAME):].strip())
    wand = _n(pr.get("wand"))
    dicke = _n(pr.get("wand_max")) or 2 * wand
    if not typ or wand <= 0 or dicke <= wand + 0.2:
        return None
    je_ende = max(0.0, _n(pr.get("a")) - typ[2])
    mm_k, n_k = 0.0, 0
    grenze = HALFEN_LIPPE_ZONE * _n(pr.get("b"))
    for e in ((sw.lesen(p.get("technik")) or {}).get("konturen") or []) if p.get("technik") else []:
        q = _n(e.get("q"))
        if not ((e.get("seite") == "Flansch oben" and q <= -grenze) or (e.get("seite") == "Flansch unten" and q >= grenze)):
            continue
        try:
            lg, _, n = sw.kontur(e)
        except ValueError:
            continue
        mm_k += lg * n
        n_k += n
    return je_ende, mm_k, n_k, dicke


def _dicken_3d(b, wand, pr=None):
    """{Dicke: Anteil} einer 3D-Bearbeitung: Dickenprofil des Endes bzw. Dicke der Kontur aus der STEP (Abschnitte
    innerhalb WANDDICKE_SCHWELLE zählen mit der Wand), sonst {Wand: 1}. Auf einem anderen Querschnitt gemessen
    (Profil von Hand geändert, pr): {Wand: 1}."""
    from . import schneidweg
    if pr and b.get("messprofil") and schneidweg.anderes_profil(b, pr):
        return {wand: 1.0}
    d = _n(b.get("dicke"))
    if d > 0:
        return {d if abs(d - wand) > WANDDICKE_SCHWELLE else wand: 1.0}
    out = {}
    if isinstance(b.get("dicken"), dict):
        for x, a in b["dicken"].items():
            try:
                x, a = float(x), float(a)
            except (TypeError, ValueError):
                continue
            if x > 0 and a > 0:
                x = x if abs(x - wand) > WANDDICKE_SCHWELLE else wand
                out[x] = out.get(x, 0.0) + a
    rest = 1.0 - sum(out.values())
    if rest > 1e-9:
        out[wand] = out.get(wand, 0.0) + rest
    return out or {wand: 1.0}


def zeit_3d(p, kopf, wand, tabellen, k, vorschuebe):
    """3D-Bearbeitung eines Teils (dreid.bearbeitungen; nur mit Häkchen und auf einer Maschine mit 3D), sonst None.
    Je Bearbeitung: Schneiddaten der Maschine bei der wirksamen Dicke Wand ÷ cos(Winkel) (Wand = echte Wanddicke aus
    der STEP je Abschnitt, _dicken_3d, Patrick 03.12.2026), Vorschub der Konturklasse
    (Gehrung = Ende: groß, Bohrung nach Hüllmaß), Einstiche mit deren Einstechzeit, × Faktor 3D der Maschine,
    + Zusatzzeit je Bearbeitung. Ergebnis dict(zeit (3D-Anteil gesamt [s]), mehr (zeit − derselbe Weg in 2D, steckt
    im Schneidweg schon drin), laenge [mm], anzahl, fehlt (Text, wenn Schneiddaten für die 3D-Dicke fehlen; mehr
    dann 0))."""
    m = maschine(kopf, k) if k else None
    if not dreid.aktiv(p) or not dreid.kann_3d(m) or not wand:
        return None
    pr = k.profile.get(p.get("profil_id")) if k else None
    bearb = [b for b in dreid.bearbeitungen(p, m, einstiche_ende((pr or {}).get("form")), profil=pr)
             if not b["fehler"]]
    h, i_, j, kv, l = vorschuebe
    if not bearb or not h:
        return None
    regel = kontur_regel(m, wand)
    faktor = _n(m.get("faktor_3d")) or 1.0
    zusatz = _n(m.get("zeit_3d"))
    zeit = ref = laenge = 0.0
    anzahl = 0
    for b in bearb:
        # Enden und die schräge Innenwand eines V-Ausschnitts (gerader Schnitt durch die Wand, kein Hüllmaß): groß
        c = 2 if b["ende"] or b.get("huelle") is None else kontur_klasse(b["huelle"], regel)
        lg, n = b["laenge"] * b["anzahl"], b["einstiche"] * b["anzahl"]
        # je Stück der Schnittkante mit seinem Kopfwinkel (Plan 3E-10 G4), sonst ein Winkel für den ganzen Schnitt
        st = b.get("abschnitte") or ()
        summe = sum(x["laenge"] for x in st)
        teile = {}
        for x in st:
            w_ = round(x["winkel"])
            teile[w_] = teile.get(w_, 0.0) + x["laenge"] / summe
        if not teile:
            teile = {b["winkel"]: 1.0}
        elif m.get("param_3d") == zeit_zusatz.JE_GEOMETRIE:     # Adige ab Werk: größter Winkel für die Geometrie
            teile = {max(teile, key=abs): 1.0}
        t3 = 0.0
        dicken = _dicken_3d(b, wand, pr)    # echte Wanddicke aus der STEP (Patrick 03.12.2026), sonst die Wand
        stuecke = sorted(((dreid.wirksame_dicke(d, w_), w_, anteil * a_d) for w_, anteil in teile.items()
                          for d, a_d in dicken.items()), reverse=True)     # größte Dicke zuerst (Meldung)
        w_ein = max(dreid.wirksame_dicke(d, w_) for w_ in teile for d in dicken)
        for dicke, w_, anteil in stuecke:
            sd = schneiddaten(m.get("maschinen_id"), p.get("werkstoff_id"), dicke, tabellen,
                              kategorie(p.get("werkstoff_id"), k), werkstoff_schneiden(p, k))
            if not (sd and _n(sd.get("vorschub_gross"))):
                return dict(zeit=0.0, mehr=0.0, laenge=0.0, anzahl=0,
                            fehlt=f"keine Schneiddaten für 3D (Dicke {zahl(dicke, 1)} mm)")
            g3 = _n(sd["vorschub_gross"])
            m3 = _n(sd.get("vorschub_mittel")) or g3
            k3 = _n(sd.get("vorschub_klein")) or m3
            t3 += 60 * lg * anteil / (k3, m3, g3)[c]
            if dicke == w_ein:          # Einstich bei der größten Schnittdicke (sichere Seite)
                ein = _n(einstechen.zeit(m, dicke, kategorie(p.get("werkstoff_id"), k), sd.get("einstechzeit")))
        ref += 60 * lg / (j, i_, h)[c] + n * _n(l)
        zeit += (t3 + n * ein) * faktor + zusatz * b["anzahl"]
        laenge += lg
        anzahl += b["anzahl"]
    return dict(zeit=zeit, mehr=zeit - ref, laenge=laenge, anzahl=anzahl, fehlt=None)


# ------------------------------------------------------------------ Stundensätze und Zeitvorgaben
MASCHINE_ZEIT = ("stundensatz", "ruestzeit", "stangenwechsel", "stangenwechsel_sn", "ruest_sonder", "gas_n2", "gas_o2",
                 "ruest_form", "satz_art", "gas_zusatz", "gas_luft")
SCHRITT_FELDER = ("schritt", "satz", "art", "parallel", "ruestzeit", "ruest_bezug", "zeit", "bezug",
                  "personen", "helfer", "satz_helfer")      # Paket B Personal (11.12.2026): ältere Snapshots ohne
VORBEREITUNG_FELDER = ("regel", "kategorie", "oberflaeche", "verpackung", "satz", "personen", "ruestzeit",
                       "zeit_stange", "zeit_m", "schaetzwert", "aktiv")          # Paket D: Regeln im Snapshot
# Besetzung der Maschine (Paket B): im Snapshot nur zur Anzeige und als Grundlage des mannlosen Betriebs, ohne Preis
MASCHINE_PERSONAL = ("bediener", "helfer",
                     # Paket C: mannloser Betrieb im Snapshot (nur mit Betriebsart; ohne sie rechnet J3 wie bisher)
                     "betriebsart", "mannlos_ab", "mannlos_satz", "mannlos_max_h", "mannlos_freigabe")


def zeitbasis_aus(maschinen_id, k, tabellen):
    """Stundensätze und Zeitvorgaben aus den Stammdaten (für den Snapshot im Angebot):
    {maschine: {maschinen_id, stundensatz, ruestzeit, stangenwechsel, stangenwechsel_sn}, saetze: {ID: €/h}, schritte: [Zeile]}."""
    m = k.maschinen.get(maschinen_id) or {}
    from . import stundensatz
    # Stundensatz ermittelt (Patrick 29.10.2026): der gerechnete Satz kommt in den Snapshot
    mz = {n: m.get(n) for n in MASCHINE_ZEIT}
    mz.update({n: m.get(n) for n in MASCHINE_PERSONAL})
    mz["satz_personal"] = stundensatz.personal_je_h(m, tabellen.get("einstellungen")) if m else None
    sw = zeit_zusatz.stangenwechsel_berechnet(m)        # Phase 3 E5: Stangenwechsel berechnet
    if sw is not None:
        mz.update(stangenwechsel=round(sw[0]), stangenwechsel_sn=round(sw[1]))
    # PDF-Prüfung 11.12.2026 (Paket 2): Rechenweg des ermittelten Satzes mit festschreiben, nur zur Anzeige im
    # Kalkulations-PDF (spätere Änderungen der Maschinendaten verfälschen ihn dann nicht); rechnet nicht mit
    rw = None
    if stundensatz.ermittelt(m):
        zeilen_rw, h_rw, satz_rw = stundensatz.posten(m, tabellen.get("einstellungen"))
        if satz_rw is not None:
            rw = dict(posten=[list(z) for z in zeilen_rw], stunden=h_rw, satz=satz_rw)
    return dict(maschine=dict(mz, maschinen_id=maschinen_id if m else None,
                              stundensatz=stundensatz.wirksam(m, tabellen.get("einstellungen")),
                              **({"rechenweg": rw} if rw else {})),
                saetze={z["satz_id"]: z.get("satz") for z in (tabellen.get("stundensaetze") or []) if z.get("satz_id")},
                schritte=[{n: z.get(n) for n in SCHRITT_FELDER} for z in (tabellen.get("arbeitsschritte") or [])
                          if z.get("schritt")],
                vorbereitung=[{n: z.get(n) for n in VORBEREITUNG_FELDER}
                              for z in (tabellen.get("materialvorbereitung") or []) if z.get("regel")])


def zeitbasis_abweichungen(zb, vorgabe):
    """Stundensätze und Zeitvorgaben eines Angebots (Snapshot zb), die von den aktuellen Stammdaten (vorgabe =
    zeitbasis_aus) abweichen, als Texte, z. B. 'Stundensatz Maschine 160 statt 150 €/h'. Ohne Snapshot: []."""
    if not isinstance(zb, dict):
        return []
    out = []
    m, mv = zb.get("maschine") or {}, vorgabe.get("maschine") or {}
    if m.get("maschinen_id") == mv.get("maschinen_id"):
        for n, titel, einheit in (("stundensatz", "Stundensatz Maschine", "€/h"), ("ruestzeit", "Rüstzeit Maschine", "min"),
                                  ("stangenwechsel", "Stangenwechsel", "s"),
                                  ("stangenwechsel_sn", "Stangenwechsel SN", "s"),
                                  ("gas_n2", "Schneidgas N₂", "€/h"), ("gas_o2", "Schneidgas O₂", "€/h"),
                                  ("ruest_form", "Rüstzuschlag je weiterer Profilform", "min")):
            if n == "stangenwechsel_sn" and n not in m:     # Snapshot vor 0.8.10: SN wie Stangenwechsel
                continue
            if _n(m.get(n)) != _n(mv.get(n)):
                out.append(f"{titel} {zahl(_n(m.get(n)))} statt {zahl(_n(mv.get(n)))} {einheit}")
    s, sv = zb.get("saetze") or {}, vorgabe.get("saetze") or {}
    for sid in sorted(set(s) | set(sv)):
        if _n(s.get(sid)) != _n(sv.get(sid)):
            out.append(f"Stundensatz {sid} {zahl(_n(s.get(sid)))} statt {zahl(_n(sv.get(sid)))} €/h")
    schr = {z.get("schritt"): z for z in zb.get("schritte") or ()}
    for z in vorgabe.get("schritte") or ():
        a = schr.get(z.get("schritt"))
        if a is None:
            continue
        for n, titel, einheit in (("ruestzeit", "Rüstzeit", "min"), ("zeit", "Zeit je Einheit", "s")):
            if _n(a.get(n)) != _n(z.get(n)):
                out.append(f"{z['schritt']}: {titel} {zahl(_n(a.get(n)))} statt {zahl(_n(z.get(n)))} {einheit}")
    return out


def zeitbasis(kopf, k, tabellen):
    """Gültige Stundensätze und Zeitvorgaben eines Angebots: der beim Anlegen gespeicherte Snapshot
    (kopf['zeitbasis']), sonst (ältere Angebote) die aktuellen Stammdaten. Gehört der Snapshot zu einer anderen
    Maschine als der gewählten, gelten deren aktuelle Werte. Ergebnis wie zeitbasis_aus plus gespeichert=True/False."""
    aktuell = zeitbasis_aus(kopf.get("maschine"), k, tabellen)
    zb = kopf.get("zeitbasis")
    if not isinstance(zb, dict):
        return dict(aktuell, gespeichert=False)
    # Stundensätze, die es beim Anlegen noch nicht gab (z. B. Programmierung), aus den Stammdaten
    out = dict(saetze=dict(aktuell["saetze"], **(zb.get("saetze") or {})), schritte=list(zb.get("schritte") or []),
               gespeichert=True,
               vorgabe_schritte=aktuell["schritte"],
               vorbereitung=list(zb.get("vorbereitung") or []))      # Snapshot vor Paket D: keine Vorbereitung
    m = zb.get("maschine") or {}
    out["maschine"] = m if m.get("maschinen_id") == kopf.get("maschine") else aktuell["maschine"]
    return out


# ------------------------------------------------------------------ Preisbasis (festgeschriebene Preise)
PREIS_FELDER = ("profil_id", "werkstoff_id", "basis", "preis", "lieferlaenge", "gueltig_ab", "lieferant")
LIEFER_FELDER = ("profil_id", "werkstoff_id", "laenge", "basis", "preis", "gueltig_ab", "lieferant")
SCHNEID_FELDER = ("maschinen_id", "werkstoff_id", "kategorie", "gas", "wand_bis", "vorschub_gross", "vorschub_mittel",
                  "vorschub_klein", "einstechzeit", "vorschub_gravur", "zeit_ecke", "duese", "gasdruck")
# Seit 29.10.2026 festgeschrieben: Zeit je Ecke (Schneiddaten) und Zeit je Kontur (Maschine). Ältere Snapshots haben
# sie nicht: sie rechnen ohne (Ecke leer = 0 s wie die Standardwerte bis dahin, Anfahren gab es noch nicht).
MASCHINE_NEU = ("zeit_kontur", "zeit_teil", "last_anteil", "stangenende", "stangenende_min", "stangenende_max",
                "min_huellkreis", "max_stange_kg", "zeit_drehen", "zeit_messen_schnell", "zeit_messen_sorgfaeltig",
                "zeit_ausrichten", "lademinimum", "zeit_hand_laden", "active_tilt", "abfall_max", "anfahrweg",
                "beschleunigung_dick", "kleines_rohr_bis", "entlade_laenge", "entlade_kg", "zeit_entnahme",
                "ganze_stange", "param_3d", "kanten_innen",
                "schwenk_ueber", "rand_ohne_einstich", "eilgang_x", "beschl_x", "drehzahl", "beschl_dreh",
                "beschl_schnitt", "gas_luft", "schwer_ab_kg", "zeit_schwer",
                "handling_laenge", "handling_kg", "zeit_handling",
                "laser_kw", "einstich_grund", "einstich_ueberwachung", "hub_z", "eilgang_z", "beschl_z",
                "zeit_regelung", "zeit_laden", "laden_parallel", "zeit_spannen", "zeit_vermessen", "zeit_naht",
                "zeit_entladen", "antast_weg", "antast_v", "hand_grund", "hand_je_kg", "hand_je_m",
                "entladen_grund", "entladen_je_m", "entladen_je_kg", "anfahrweg_zugabe",
                "faktor_schneiden", "faktor_einstechen", "faktor_ecken", "faktor_bewegen", "faktor_neben",
                "hub_ab_weg", "hub_sicherheit", "froschsprung", "vorschub_ausnutzung", "dyn_voll_kg", "dyn_min",
                "vorschub_rest",
                *[f"faktor_{b}_{kurz}" for kurz in ("es", "alu", "bunt") for b in BAUSTEINE])


# Einstellungen, die den Preis eines Angebots ändern und nicht (nur) im Angebotskopf stehen; die Kalkulationswerte des
# Angebots (angebot.KALKULATION) zählen mit, weil ältere Angebote ohne eigene Werte mit den Einstellungen rechnen.
GEWINN_STUFEN = 5      # gestaffelter Gewinn: bis zu 4 Grenzen, 5 Sätze (Patrick 29.10.2026)
EINST_FEST = ("zuschlag_material", "zuschlag_fertigung", "mindestpreis", "haendler_mehr_kurz", "haendler_mehr_lang",
              "haendler_mehr_grenze", "zuschlag_fremdleistung", "gewinn", "ruesten_abmessung", "pauschale_abmessung",
              "programmierung_teil", "programmierung_zeit", "programmierung_kontur", "angebotsaufschlag",
              "handling_beistellung", "gewinn_basis", "zuschnitt_kosten", "preisregeln", "ausschuss", "schrott_anteil",
              "preiseinheit_ab", "gaspreis_n2", "gaspreis_o2", "gas_faktor", "gas_rechnen",
              *(f"gewinn_bis_{i}" for i in range(1, GEWINN_STUFEN)), *(f"gewinn_satz_{i}" for i in range(1, GEWINN_STUFEN + 1)),
              "gewinn_material", "ruesten_abmessung_wand", "programmierung_wiederholteil", "ausschuss_hundert",
              "sd_interpolieren", "programmierung_gleich", "muster_mehrverschnitt", "zeugnis_preis",
              "programmierung_ende", "ausschuss_regeln", "faktor_laserzeit", "laserzeit_berechnet")
# Seit 02.11.2026 festgeschrieben (Prüfung Kalkulationsbasis 3, 4, 8): ältere Snapshots rechnen ohne (leer = aus)
EINST_KB = ("gewinn_material", "ruesten_abmessung_wand", "programmierung_wiederholteil")
# Ausschuss im Hundert (Prüfung Kalkulationsbasis 6): Mehrmenge = Ausschuss ÷ (1 − Ausschuss); festgeschriebene
# Angebote ohne Merker 'ausschuss_hundert' rechnen wie verschickt mit Ausschuss × Kosten
AUSSCHUSS_HUNDERT = "ja"


def ausschuss_faktor(einst):
    """Mehrkosten-Anteil des Ausschusses: a ÷ (1 − a) (Vorgabe), festgeschrieben vor dem 02.11.2026 a."""
    a = min(max(_n((einst or {}).get("ausschuss")), 0.0), 0.5)
    if (einst or {}).get("ausschuss_hundert", AUSSCHUSS_HUNDERT) != AUSSCHUSS_HUNDERT:
        return a
    return a / (1 - a) if a else 0.0


def zeugnis_je_abmessung(kopf, einst):
    """MAT-016 (Roadmap Phase 1): Kosten je Abmessung für das Werkszeugnis 3.1 (Einstellung zeugnis_preis), nur wenn
    das Angebot „Werkszeugnis 3.1 verlangt“; sonst und in älteren festgeschriebenen Angeboten ohne den Wert 0."""
    if (kopf or {}).get("zeugnis_31") != "ja":
        return 0.0
    return max(_n((einst or {}).get("zeugnis_preis")), 0.0)


def gewinn_material(einst):
    """Gewinn auf Material als Anteil (Einstellung in %) oder None = wie der Gewinn (Prüfung Kalkulationsbasis 8,
    Vorgabe leer)."""
    w = (einst or {}).get("gewinn_material")
    return float(w) / 100 if isinstance(w, (int, float)) and not isinstance(w, bool) and w >= 0 else None
# Seit 29.10.2026 festgeschrieben (Plan „Kalkulation und Berechnung verbessern“): ältere Snapshots rechnen ohne
# Ausschuss und Schrotterlös, zeigen jeden Preis je Stück und rechnen Schneidgas nur mit €/h der Maschine
EINST_NEU = ("ausschuss", "schrott_anteil", "preiseinheit_ab", "gaspreis_n2", "gaspreis_o2", "gewinn_bis_1",
             "muster_mehrverschnitt",      # 12.11.2026 Plan PROfirst H1: ältere Snapshots ohne
             "zeugnis_preis",              # 13.11.2026 MAT-016: ältere Snapshots ohne Zeugniskosten
             "programmierung_ende")        # 13.11.2026 CALC-020: ältere Snapshots ohne Zeit je schrägem Ende
# Worauf der Gewinn rechnet (Einstellung gewinn_basis, nicht im Einstellungsdialog): seit 23.10.2026 auf die Selbstkosten
# (Herstellkosten + Programmierung + Pauschale je Abmessung + Angebotsaufschlag + Zukaufteile; Fracht ohne Gewinn),
# davor nur auf die Herstellkosten. Festgeschriebene Angebote ohne diesen Wert rechnen wie bisher (Patrick 23.10.2026).
GEWINN_SELBST, GEWINN_HERSTELL = "Selbstkosten", "Herstellkosten"


# Preisregeln aus der Prüfung der Preisberechnung (Patrick 26.10.2026, "alle a außer 8"): Zuschnittkosten des
# Lieferanten in den Stangenkosten, Mindestpreis auf die Ware ohne Fracht nach Skonto, kein Gewinn auf Zukaufteile
# (nur ihr Aufschlag), Stangenwechsel nach Stangenanteil und Rüsten Maschine nach Maschinenzeit verteilt.
# Festgeschriebene Angebote ohne diesen Wert rechnen wie verschickt (Einstellung preisregeln, nicht im Dialog).
PREISREGELN_NEU, PREISREGELN_ALT = "2026-10-26", "bis 2026-10-25"


def rundung_kaufm(tabellen):
    """True: Richtpreise Dreh-/Frästeil kaufmännisch gerundet (Vorgabe seit der Systemprüfung 17.11.2026, CALC-01);
    False: festgeschriebenes Angebot von davor (Merker 'rundung_kaufm' fehlt im Snapshot), rundet wie verschickt mit
    round() (halber Cent zur geraden Ziffer)."""
    return (((tabellen or {}).get("einstellungen") or {}).get("rundung_kaufm") or "ja") != "nein"


def neue_preisregeln(einst):
    """True: Preisregeln vom 26.10.2026 (Vorgabe); False: festgeschriebenes Angebot von davor."""
    return (einst or {}).get("preisregeln") != PREISREGELN_ALT


def gewinn_auf_selbstkosten(einst):
    """True: Gewinn auf die Selbstkosten (Vorgabe); False: nur auf die Herstellkosten (festgeschrieben vor dem 23.10.2026)."""
    return (einst or {}).get("gewinn_basis") != GEWINN_HERSTELL


def _preis_schl(z):
    return f"{z.get('profil_id')}|{z.get('werkstoff_id')}"


def preisbasis_aus(kopf, positionen, k, tabellen, datum=None):
    """Materialpreise und Schneiddaten, mit denen das Angebot rechnet (für den Snapshot im Angebot):
    {datum, maschine, preise: [Zeile je Profil + Werkstoff der Positionen], schneiddaten: [Zeilen der Maschine für
    die Werkstoffe und Kategorien der Positionen], tonnenpreise: {Werkstoff: €/t}, aufpreise: {Oberfläche: €/m}}.
    k und tabellen sind die gültigen Werte (bei festgeschriebenen Angeboten nach preisbasis_anwenden)."""
    import datetime
    werkstoffe = {p.get("werkstoff_id") for p in positionen if not _leer(p.get("werkstoff_id"))}
    kombis = {(p.get("profil_id"), p.get("werkstoff_id")) for p in positionen
              if not _leer(p.get("profil_id")) and not _leer(p.get("werkstoff_id"))}
    kats = {kategorie(w, k) for w in werkstoffe} - {None, ""}
    preise = []
    for pid, wid in sorted(kombis, key=str):
        z = preis_zeile(pid, wid, k, tabellen)
        # ohne Zeile: Merker (Preisbasis leer = Tonnenpreis), damit eine später angelegte Zeile nicht gilt
        preise.append({n: z.get(n) for n in PREIS_FELDER} if z is not None
                      else dict(profil_id=pid, werkstoff_id=wid, basis=None))
    m = kopf.get("maschine")
    sd = [{n: z.get(n) for n in SCHNEID_FELDER} for z in tabellen["schneiddaten"] if z.get("maschinen_id") == m
          and (z.get("werkstoff_id") in werkstoffe or _leer(z.get("werkstoff_id")) and z.get("kategorie") in kats)]
    ofl = {oberflaeche_von(p) for p in positionen} - {""}
    lief = [{n: z.get(n) for n in LIEFER_FELDER} for pid, wid in sorted(kombis, key=str)
            for z in lieferlaengen(pid, wid, k, tabellen, auto=False)]
    profile = sorted({p.get("profil_id") for p in positionen if not _leer(p.get("profil_id"))}, key=str)
    einst = tabellen.get("einstellungen") or {}
    return dict(datum=datum or datetime.date.today().isoformat(), maschine=m, preise=preise, schneiddaten=sd,
                lieferlaengen=lief,
                tonnenpreise={w: (k.werkstoffe.get(w) or {}).get("tonnenpreis") for w in sorted(werkstoffe, key=str)},
                # ab 24.10.2026 (Schema 55): Schneidgas und Vorschub-Faktor der Werkstoffe (nur gesetzte)
                werkstoff_laser={w: v for w in sorted(werkstoffe, key=str) if (v := _laser_werte(k.werkstoffe.get(w)))},
                # ab 29.10.2026 (Schema 68): Teuerungszuschlag der Werkstoffe (nur gesetzte)
                teuerung={w: v for w in sorted(werkstoffe, key=str) if (v := _teuerung_werte(k.werkstoffe.get(w)))},
                # ab 23.11.2026 (Materialplattform, Schema 103): Dichte der Werkstoffe (Gewicht = Preis bei €/kg)
                werkstoff_dichte={w: (k.werkstoffe.get(w) or {}).get("dichte") for w in sorted(werkstoffe, key=str)},
                aufpreise={o: (k.oberflaechen.get(o) or {}).get("aufpreis_m") for o in sorted(ofl)},
                # ab 28.10.2026 (Plan Abrechnungsregeln): Basis der Aufpreise und Regeln der Zusatzarbeiten
                aufpreis_basen={o: (k.oberflaechen.get(o) or {}).get("aufpreis_basis") or "€/m" for o in sorted(ofl)},
                zusatz_regeln=zusatz_regeln_aus(tabellen, datum),
                # ab 11.11.2026 (Vorschläge V4, Schema 82): Zuschlag-Regeln der Angebotsregeln
                angebotsregeln=_angebotsregeln_aus(tabellen),
                # ab 0.7.0: Gewinde, preisrelevante Einstellungen, Profil- und Maschinenzeile (Prüfbericht B-4)
                gewinde=[dict(z) for z in tabellen.get("gewinde") or []],
                # ab 12.11.2026 (Plan X4, Schema 84): Qualitätsstufen
                qualitaetsstufen=[dict(z) for z in tabellen.get("qualitaetsstufen") or []],
                einstellungen=dict({n: einst.get(n) for n in EINST_FEST if n in einst},
                                   gewinn_basis=einst.get("gewinn_basis") or GEWINN_SELBST,
                                   preisregeln=einst.get("preisregeln") or PREISREGELN_NEU,
                                   # ab 02.11.2026 (Prüfung Kalkulationsbasis 2 und 6)
                                   sd_interpolieren=einst.get("sd_interpolieren") or SD_INTERPOLIEREN,
                                   # ab 16.11.2026 (Plan Laserzeit vollständig berechnen)
                                   laserzeit_berechnet=einst.get("laserzeit_berechnet") or LASERZEIT_BERECHNET,
                                   ausschuss_hundert=einst.get("ausschuss_hundert") or AUSSCHUSS_HUNDERT,
                                   # ab 11.11.2026 (Plan Kalkulation A3)
                                   programmierung_gleich=einst.get("programmierung_gleich") or "ja",
                                   # ab 17.11.2026 (Systemprüfung CALC-01): Richtpreise kaufmännisch gerundet
                                   rundung_kaufm=einst.get("rundung_kaufm") or "ja",
                                   # ab 16.12.2026 (Plan Gewinde mit Zeiten): Gewindezeiten und ihre Vorgaben
                                   **_gewinde_einst(einst)),
                profile={pid: {n: v for n, v in k.profile[pid].items() if n not in OHNE_SNAPSHOT}
                         for pid in profile if pid in k.profile},
                maschinen={m: dict(k.maschinen[m])} if m in k.maschinen else {})


def _gewinde_einst(einst):
    """Gewindezeiten (Merker) und ihre Vorgaben für den Snapshot (gewinde.VORGABEN); fehlende = Vorgabe."""
    gw = _gewinde_modul()
    out = {n: gw.einstellung(einst, n) for n in gw.VORGABEN}
    out[gw.MERKER] = einst.get(gw.MERKER) or gw.ZEITEN_AN
    return out


OHNE_SNAPSHOT = ("archiviert",)     # Felder der Profile ohne Einfluss auf die Rechnung (nicht festschreiben)


def _angebotsregeln_aus(tabellen):
    from . import angebotsregeln
    return angebotsregeln.fuer_snapshot(tabellen.get("angebotsregeln"))


def zusatz_regeln_aus(tabellen, datum=None):
    """Regeln der Zusatzarbeiten für den Snapshot: {regeln: [aktive Regeln mit Preis oder automatisch], staende:
    {Zusatzarbeit: Preisstand} für die automatischen (damit ein festgeschriebenes Angebot auch deren Preis behält)}."""
    from . import zusatz_regeln as zr
    from .stammdaten import ARBEITSGANG_REGELN
    # GEO-009 (Schema 86): Bohrung Ø und Wand nur, wenn gesetzt, damit ältere Snapshots gleich bleiben
    neu_leer = ("bohr_von", "bohr_bis", "wand_von", "wand_bis")
    regeln = [{f.name: r.get(f.name) for f in ARBEITSGANG_REGELN.felder
               if f.name not in neu_leer or not _leer(r.get(f.name))} for r in tabellen.get("arbeitsgang_regeln") or ()
              if zr.aktiv(r) and (zr.preisrelevant(r) or zr.zuordnung(r) == zr.AUTOMATISCH)]
    katalog = {z.get("name"): z for z in tabellen.get("zusatzarbeiten") or ()}
    saetze = stundensaetze(tabellen)
    auto = {r["zusatzarbeit"] for r in regeln if zr.zuordnung(r) == zr.AUTOMATISCH}
    staende = dict(tabellen.get("zusatz_auto_staende") or {})
    staende.update({n: zusatz_stand(katalog[n], saetze, datum) for n in sorted(auto)
                    if n in katalog and katalog[n].get("aktiv") != "nein" and n not in staende})
    return dict(regeln=regeln, staende={n: staende[n] for n in sorted(auto) if n in staende})


def preisbasis_anwenden(kopf, k, tabellen):
    """Gültige (k, tabellen) eines Angebots: Werte aus dem Snapshot kopf['preisbasis'] gehen den aktuellen
    Stammdaten vor; was der Snapshot nicht enthält (später hinzugefügte Profile, Werkstoffe, Oberflächen oder eine
    andere Maschine), kommt aus den aktuellen Stammdaten. Ohne Snapshot unverändert."""
    import dataclasses
    pb = kopf.get("preisbasis")
    if not isinstance(pb, dict):
        return k, tabellen
    # Unveränderte Zeilen bleiben die Zeilen der Stammdaten (gleiche Prüfsummen, z. B. für die Staffelpreise).
    tab = dict(tabellen)
    fest = {_preis_schl(z): z for z in pb.get("preise") or []}
    gleich = lambda a, b, felder: all(a.get(n) == b.get(n) for n in felder)
    tab["preise"] = [z if _preis_schl(z) not in fest or gleich(z, fest[_preis_schl(z)], PREIS_FELDER)
                     else fest[_preis_schl(z)] for z in tabellen["preise"]]
    vorhanden = {_preis_schl(z) for z in tabellen["preise"]}
    tab["preise"] += [z for s, z in fest.items() if s not in vorhanden and z.get("basis")]
    if "lieferlaengen" in pb:      # Snapshots vor den Lieferlängen: aktuelle Lieferlängen
        projektion = lambda zeilen: sorted(json.dumps({n: z.get(n) for n in LIEFER_FELDER}, sort_keys=True)
                                           for z in zeilen)
        betroffen = lambda z: _preis_schl(z) in fest
        aktuell = [z for z in tabellen.get("lieferlaengen") or [] if betroffen(z)]
        if projektion(aktuell) != projektion(pb["lieferlaengen"]):
            tab["lieferlaengen"] = [z for z in tabellen.get("lieferlaengen") or [] if not betroffen(z)] \
                + [dict(z) for z in pb["lieferlaengen"]]
    if pb.get("maschine") == kopf.get("maschine"):
        sd = pb.get("schneiddaten") or []
        werkstoffe = {z.get("werkstoff_id") for z in sd if not _leer(z.get("werkstoff_id"))} \
            | set(pb.get("tonnenpreise") or {})
        kats = {kategorie(w, k) for w in werkstoffe} - {None, ""}
        # Zeilen der Maschine für die Werkstoffe und Kategorien des Snapshots kommen aus dem Snapshot
        betroffen = lambda z: z.get("maschinen_id") == pb["maschine"] and (
            z.get("werkstoff_id") in werkstoffe or _leer(z.get("werkstoff_id")) and z.get("kategorie") in kats)
        aktuell = [z for z in tabellen["schneiddaten"] if betroffen(z)]
        projektion = lambda zeilen: sorted(json.dumps({n: z.get(n) for n in SCHNEID_FELDER}, sort_keys=True)
                                           for z in zeilen)
        if projektion(aktuell) != projektion(sd):
            tab["schneiddaten"] = sd + [z for z in tabellen["schneiddaten"] if not betroffen(z)]
    if "gewinde" in pb and _json_liste(pb["gewinde"]) != _json_liste(tabellen.get("gewinde") or []) and (
            any(n in z for z in pb["gewinde"] for n in GEWINDE_ZEIT_FELDER)
            or _gewinde_ohne_zeit(pb["gewinde"]) != _gewinde_ohne_zeit(tabellen.get("gewinde") or [])):
        # Snapshots vor den Drehzahlen (16.12.2026) mit gleichen Preisen behalten die Zeilen der Stammdaten
        tab["gewinde"] = [dict(z) for z in pb["gewinde"]]
    fest = pb.get("einstellungen") or {}
    e = dict(tabellen.get("einstellungen") or {})
    e.update(fest)
    if "programmierung_teil" in fest and "programmierung_zeit" not in fest:
        e["programmierung_zeit"] = None     # vor 0.8.22 festgeschrieben: Betrag je Position statt Zeit
    if "gewinn_basis" not in fest:
        e["gewinn_basis"] = GEWINN_HERSTELL     # festgeschrieben vor dem 23.10.2026: Gewinn nur auf die Herstellkosten
    if "preisregeln" not in fest:
        e["preisregeln"] = PREISREGELN_ALT      # festgeschrieben vor dem 26.10.2026: Preisregeln wie verschickt
    if "zuschnitt_kosten" not in fest:
        e["zuschnitt_kosten"] = 0.0
    # festgeschrieben vor dem 02.11.2026: Schneiddaten der Stufe, Ausschuss einfach, ohne die neuen Werte
    # festgeschrieben vor dem 11.11.2026 (Plan Kalkulation A3): Programmierung je Position wie verschickt
    for n in ("sd_interpolieren", "ausschuss_hundert", "programmierung_gleich", "laserzeit_berechnet"):
        if n not in fest:
            e[n] = "nein"
    for n in EINST_KB:
        if n not in fest:
            e[n] = None
    for n in EINST_NEU:
        if n not in fest:
            e[n] = 0.0
    if "ausschuss_regeln" not in fest:
        e["ausschuss_regeln"] = ""      # 13.11.2026 CALC-018: ältere Snapshots ohne Ausschuss nach Regel
    if "faktor_laserzeit" not in fest:
        e["faktor_laserzeit"] = 1.0     # 16.11.2026: ältere Snapshots ohne Hochrechnung der Laserzeit
    if "rundung_kaufm" not in fest:
        e["rundung_kaufm"] = "nein"     # 17.11.2026 CALC-01: ältere Snapshots runden Richtpreise wie verschickt
    if "gewinde_zeiten" not in fest:
        e["gewinde_zeiten"] = "nein"    # 16.12.2026: ältere Snapshots ohne Gewindezeit (Zeiten wie verschickt)
    tab["einstellungen"] = e
    # Regeln der Zusatzarbeiten: wie festgeschrieben; festgeschrieben vor dem 28.10.2026: ohne Regeln
    zr_fest = pb.get("zusatz_regeln") if isinstance(pb.get("zusatz_regeln"), dict) else {}
    tab["arbeitsgang_regeln"] = [dict(z) for z in zr_fest.get("regeln") or ()]
    tab["zusatz_auto_staende"] = dict(zr_fest.get("staende") or {})
    # Zuschlag-Regeln der Angebotsregeln wie festgeschrieben; festgeschrieben vor dem 11.11.2026: ohne (wie verschickt)
    tab["angebotsregeln"] = [dict(z) for z in pb.get("angebotsregeln") or ()]
    # Qualitätsstufen wie festgeschrieben; vor dem 12.11.2026 festgeschrieben: ohne (es gab keine Qualitätskosten)
    tab["qualitaetsstufen"] = [dict(z) for z in pb.get("qualitaetsstufen") or ()]
    ws = {w: dict(z, tonnenpreis=pb["tonnenpreise"][w]) if w in (pb.get("tonnenpreise") or {}) else z
          for w, z in k.werkstoffe.items()}
    if isinstance(pb.get("werkstoff_laser"), dict):     # ältere Snapshots: aktuelle Werte
        fest_l = pb["werkstoff_laser"]
        ws = {w: dict(z, **{n: (fest_l.get(w) or {}).get(n) for n in LASER_FELDER})
              if w in (pb.get("tonnenpreise") or {}) and _laser_werte(z) != (fest_l.get(w) or {}) else z
              for w, z in ws.items()}
    fest_t = pb.get("teuerung") if isinstance(pb.get("teuerung"), dict) else {}   # vor dem 29.10.2026: ohne Zuschlag
    ws = {w: dict(z, **{n: (fest_t.get(w) or {}).get(n) for n in TEUERUNG_FELDER})
          if w in (pb.get("tonnenpreise") or {}) and _teuerung_werte(z) != (fest_t.get(w) or {}) else z
          for w, z in ws.items()}
    if isinstance(pb.get("werkstoff_dichte"), dict):    # vor dem 23.11.2026 festgeschrieben: aktuelle Dichte
        ws = {w: dict(z, dichte=pb["werkstoff_dichte"][w])
              if w in pb["werkstoff_dichte"] and pb["werkstoff_dichte"][w] is not None
              and z.get("dichte") != pb["werkstoff_dichte"][w] else z for w, z in ws.items()}
    basen = pb.get("aufpreis_basen") or {}      # vor dem 28.10.2026 festgeschrieben: €/m
    of = {o: dict(z, aufpreis_m=pb["aufpreise"][o], aufpreis_basis=basen.get(o) or "€/m")
          if o in (pb.get("aufpreise") or {}) else z for o, z in k.oberflaechen.items()}
    pr = {pid: _fest(z, (pb.get("profile") or {}).get(pid)) for pid, z in k.profile.items()}
    ma = {m: _maschine_fest(z, (pb.get("maschinen") or {}).get(m)) if m == kopf.get("maschine") else z
          for m, z in k.maschinen.items()}
    return dataclasses.replace(k, werkstoffe=ws, oberflaechen=of, profile=pr, maschinen=ma), tab


LASER_FELDER = ("gas_vorgabe", "vorschub_faktor")
TEUERUNG_FELDER = ("teuerung_art", "teuerung_wert", "teuerung_stand")


def _teuerung_werte(z):
    """Festgeschriebener Teuerungszuschlag eines Werkstoffs (nur gesetzte Felder, nur mit wirksamem Zuschlag)."""
    if not z or teuerung(z.get("werkstoff_id"), None, z) is None:
        return {}
    return {n: z.get(n) for n in TEUERUNG_FELDER if not _leer(z.get(n))}


def _laser_werte(z):
    """Festgeschriebene Lasereigenschaften eines Werkstoffs (nur gesetzte Felder)."""
    return {n: (z or {}).get(n) for n in LASER_FELDER if not _leer((z or {}).get(n))}


def _json_liste(zeilen):
    return sorted(json.dumps(z, sort_keys=True, default=str) for z in zeilen)


# Spalten der Stammdaten Gewinde, die nur die Zeit betreffen (16.12.2026, Schema 115): ältere Snapshots haben sie nicht;
# Vergleiche des Preises lassen sie weg, damit ältere Angebote nicht als geändert gelten
GEWINDE_ZEIT_FELDER = ("drehzahl_schneiden", "drehzahl_formen")


def _gewinde_ohne_zeit(zeilen):
    return _json_liste({n: w for n, w in z.items() if n not in GEWINDE_ZEIT_FELDER} for z in zeilen)


def _gewinde_zeit_vergleich(zeilen):
    return _json_liste({n: z.get(n) for n in ("gewinde",) + GEWINDE_ZEIT_FELDER} for z in zeilen)


def _maschine_fest(aktuell, fest):
    """Maschinenzeile eines festgeschriebenen Angebots (_fest); Felder, die es beim Festschreiben noch nicht gab
    (MASCHINE_NEU), gelten als leer."""
    z = _fest(aktuell, fest)
    if isinstance(fest, dict):
        z = dict(z, **{n: None for n in MASCHINE_NEU if n not in fest})
    return z


def _ohne_spaetere(neu, alt):
    """Zeile der aktuellen Stammdaten ohne leere Felder, die es in der festgeschriebenen Zeile noch nicht gab
    (sonst meldet jedes ältere Angebot eine Änderung, nur weil ein Feld dazugekommen ist)."""
    if not isinstance(neu, dict) or not isinstance(alt, dict):
        return neu
    return {n: v for n, v in neu.items() if n in alt or not _leer(v)}


def _fest(aktuell, fest):
    """Zeile aus dem Snapshot, wenn sie abweicht (gleiche Zeile bleibt die der Stammdaten), sonst die aktuelle."""
    if not isinstance(fest, dict) or json.dumps(fest, sort_keys=True, default=str) == \
            json.dumps(_ohne_spaetere(aktuell, fest), sort_keys=True, default=str):
        return aktuell
    return dict(aktuell, **fest)


def einstellungen_fest(tabellen, einst):
    """Einstellungen eines Angebots: die festgeschriebenen (tabellen nach preisbasis_anwenden) gehen den aktuellen
    vor."""
    out = dict(einst)
    fest = tabellen.get("einstellungen") or {}
    for n in EINST_FEST:
        if n in fest:
            out[n] = fest[n]
    return out


def _vergleich(pb):
    """Vergleichbarer Inhalt eines Snapshots (ohne Datum), Schneiddaten unabhängig von der Reihenfolge."""
    sd = sorted((json.dumps(z, sort_keys=True) for z in pb.get("schneiddaten") or []))
    lief = sorted(json.dumps(z, sort_keys=True) for z in pb.get("lieferlaengen") or [])
    return dict(maschine=pb.get("maschine"), preise={_preis_schl(z): z for z in pb.get("preise") or []}, schneiddaten=sd,
                tonnenpreise=pb.get("tonnenpreise") or {}, aufpreise=pb.get("aufpreise") or {}, lieferlaengen=lief,
                gewinde=_gewinde_ohne_zeit(pb.get("gewinde") or []), einstellungen=pb.get("einstellungen") or {},
                gewinde_zeit=(_gewinde_zeit_vergleich(pb.get("gewinde") or [])
                              if (pb.get("einstellungen") or {}).get("gewinde_zeiten") else None),
                profile=pb.get("profile") or {}, maschinen=pb.get("maschinen") or {},
                werkstoff_laser=pb.get("werkstoff_laser") if "werkstoff_laser" in pb else None,
                aufpreis_basen=pb.get("aufpreis_basen") if "aufpreis_basen" in pb else None,
                teuerung=pb.get("teuerung") or {},          # vor dem 29.10.2026 festgeschrieben: ohne Zuschlag
                werkstoff_dichte=pb.get("werkstoff_dichte") if "werkstoff_dichte" in pb else None,
                zusatz_regeln=_regeln_vergleich(pb["zusatz_regeln"]) if "zusatz_regeln" in pb else None)


def _regeln_vergleich(zr):
    """Regeln und Preisstände eines Snapshots ohne Datum."""
    zr = zr if isinstance(zr, dict) else {}
    staende = {n: {a: b for a, b in (st or {}).items() if a != "datum"} for n, st in (zr.get("staende") or {}).items()}
    return dict(regeln=_json_liste(zr.get("regeln") or []), staende=staende)


def preisbasis_gleich(a, b):
    """Gleiche festgeschriebene Werte (Datum zählt nicht)."""
    return _vergleich(a) == _vergleich(b)


def preisbasis_abweichung(kopf, k, tabellen):
    """Was sich in den aktuellen Stammdaten gegenüber den festgeschriebenen Preisen des Angebots geändert hat:
    Liste lesbarer Texte (leer = nichts geändert oder nichts festgeschrieben). k, tabellen: aktuelle Stammdaten."""
    pb = kopf.get("preisbasis")
    if not isinstance(pb, dict):
        return []
    alt = _vergleich(pb)
    # dieselben Profile, Werkstoffe und Oberflächen wie im Snapshot, Werte aus den aktuellen Stammdaten
    umfang = ([dict(profil_id=z.get("profil_id"), werkstoff_id=z.get("werkstoff_id")) for z in pb.get("preise") or []]
              + [dict(werkstoff_id=w) for w in pb.get("tonnenpreise") or {}]
              + [dict(oberflaeche=o) for o in pb.get("aufpreise") or {}])
    neu_pb = preisbasis_aus(dict(kopf, maschine=pb.get("maschine")), umfang, k, tabellen)
    alt_sd = pb.get("schneiddaten") or []
    if alt_sd and not any("zeit_ecke" in z for z in alt_sd):     # vor dem 29.10.2026 ohne Zeit je Ecke
        neu_pb["schneiddaten"] = [{n: v for n, v in z.items() if n != "zeit_ecke"} for z in neu_pb["schneiddaten"]]
    neu_pb["maschinen"] = {m: _ohne_spaetere(z, (pb.get("maschinen") or {}).get(m))
                           for m, z in neu_pb["maschinen"].items()}
    neu = _vergleich(neu_pb)
    def text(z):
        return f"{zahl(z.get('preis'))} {z['basis']}" if z and z.get("basis") else "Tonnenpreis"

    out = []
    for s, z in alt["preise"].items():
        n = neu["preise"].get(s) or {}
        if (n.get("basis"), n.get("preis"), n.get("lieferlaenge")) != \
                (z.get("basis"), z.get("preis"), z.get("lieferlaenge")):
            out.append(f"Preis {s.replace('|', ' / ')}: {text(z)} → {text(n)}")
    for w, t in alt["tonnenpreise"].items():
        if neu["tonnenpreise"].get(w) != t:
            out.append(f"Tonnenpreis {w}: {zahl(t)} → {zahl(neu['tonnenpreise'].get(w))} €/t")
    for o, a in alt["aufpreise"].items():
        if neu["aufpreise"].get(o) != a:
            out.append(f"Aufpreis {o}: {zahl(a)} → {zahl(neu['aufpreise'].get(o))} € je "
                       f"{(alt['aufpreis_basen'] or {}).get(o, '€/m').removeprefix('€/')}")
    if alt["aufpreis_basen"] is not None:
        for o, b in alt["aufpreis_basen"].items():
            if (neu["aufpreis_basen"] or {}).get(o, b) != b:
                out.append(f"Aufpreis {o}: je {b} → je {neu['aufpreis_basen'].get(o)}")
    if alt["zusatz_regeln"] is not None and alt["zusatz_regeln"] != neu["zusatz_regeln"]:
        out.append("Regeln der Zusatzarbeiten (Arbeitsgang-Regeln mit Preis oder automatisch) geändert")
    if alt["schneiddaten"] != neu["schneiddaten"]:
        out.append(f"Schneiddaten der Maschine {pb.get('maschine')} geändert")
    if alt["werkstoff_laser"] is not None:
        for w in pb.get("tonnenpreise") or {}:
            if (alt["werkstoff_laser"].get(w) or {}) != (neu["werkstoff_laser"].get(w) or {}):
                out.append(f"Schneidgas/Vorschub-Faktor {w} geändert")
    for w in pb.get("tonnenpreise") or {}:
        a, n = alt["teuerung"].get(w) or {}, neu["teuerung"].get(w) or {}
        if a != n:
            t = lambda v: f"{zahl(_n(v.get('teuerung_wert')))} {v.get('teuerung_art')}" if v else "ohne"
            out.append(f"Teuerungszuschlag {w}: {t(a)} → {t(n)}" if t(a) != t(n)
                       else f"Teuerungszuschlag {w}: Stand geändert")
    for w, d in (alt["werkstoff_dichte"] or {}).items():
        if d is not None and (neu["werkstoff_dichte"] or {}).get(w) != d:
            out.append(f"Dichte {w}: {zahl(d)} → {zahl((neu['werkstoff_dichte'] or {}).get(w))} kg/dm³")
    if "lieferlaengen" in pb and alt["lieferlaengen"] != neu["lieferlaengen"]:
        out.append("Lieferlängen geändert")
    if "gewinde" in pb and alt["gewinde"] != neu["gewinde"]:
        out.append("Gewinde (Preis oder Zeit) geändert")
    elif alt.get("gewinde_zeit") is not None and alt["gewinde_zeit"] != neu.get("gewinde_zeit"):
        out.append("Gewinde (Drehzahl für die Zeit) geändert")
    basis_alt = alt["einstellungen"].get("gewinn_basis") or GEWINN_HERSTELL
    basis_neu = neu["einstellungen"].get("gewinn_basis") or GEWINN_SELBST
    if basis_alt != basis_neu:
        out.append(f"Gewinn auf {basis_alt} → auf {basis_neu}")
    if (alt["einstellungen"].get("preisregeln") or PREISREGELN_ALT) != PREISREGELN_NEU:
        out.append("Preisregeln vom 26.10.2026 (Zuschnittkosten, Mindestpreis ohne Fracht, Zukaufteile ohne Gewinn, "
                   "Verteilung Rüsten/Stangenwechsel)")
    from .stammdaten import EINSTELLUNG
    for n, w in alt["einstellungen"].items():
        eigen = isinstance(kopf.get(n), (int, float)) and not isinstance(kopf.get(n), bool)   # Wert im Angebot gilt
        if neu["einstellungen"].get(n) != w and n in EINSTELLUNG and not eigen:
            e = EINSTELLUNG[n]
            wert = (lambda x: f"{zahl(100 * _n(x))} %") if e.art == "anteil" else (lambda x: zahl(_n(x)))
            out.append(f"Einstellung {e.titel}: {wert(w)} → {wert(neu['einstellungen'].get(n))}")
    for pid, z in alt["profile"].items():
        if json.dumps(z, sort_keys=True, default=str) != json.dumps(neu["profile"].get(pid), sort_keys=True, default=str):
            out.append(f"Profil {pid} geändert")
    for m, z in alt["maschinen"].items():
        if json.dumps(z, sort_keys=True, default=str) != json.dumps(neu["maschinen"].get(m), sort_keys=True, default=str):
            out.append(f"Maschine {m} geändert")
    return out


def verschickt_abweichung(preisbasis, verkauf):
    """Text, wenn der Verkaufspreis netto vom zuletzt verschickten Angebots-PDF abweicht (Positionen oder Werte des
    Angebots geändert), z. B. 'Weicht vom verschickten Angebot (22.10.2026: 487,39 €) ab: +121,22 €'; sonst None."""
    v = (preisbasis or {}).get("verschickt") if isinstance(preisbasis, dict) else None
    if not isinstance(v, dict) or not isinstance(v.get("netto"), (int, float)) or verkauf is None:
        return None
    diff = round(verkauf - v["netto"], 2)
    if abs(diff) < 0.005:
        return None
    from .ausgabe import datum_text
    return (f"Weicht vom verschickten Angebot ({datum_text(v.get('datum'))}: {zahl(v['netto'], 2)} €) ab: "
            f"{'+' if diff > 0 else '−'}{zahl(abs(diff), 2)} €")


def freigabe_punkte(kopf, positionen, status, stand, summen, staffeln_veraltet=0, gueltig_bis=None, heute=None,
                    **weitere):
    """'Prüfen vor Freigabe' (Prüfbericht C-2, 3.4), seit Plan A2 der Angebots-Check (angebot_check.punkte): alle
    offenen Punkte vor dem Angebots-PDF als Liste von Paaren (Art, Text) mit ziel und details; Art FEHLER, WARNUNG
    oder HINWEIS. weitere: kalk_zeilen, kunde, preis_abweichung, mindestmarge, admin, laser_hinweise,
    staffel_widersprueche, plausibel."""
    from .angebot_check import punkte
    return punkte(kopf, positionen, status, stand, summen, staffeln_veraltet, gueltig_bis, heute, **weitere)


def _schritt_satz(zb, schritt, name=None):
    """(Stundensatz-ID, €/h) eines Arbeitsschritts; fehlt er, der Vorgabesatz des Schritts (SCHRITT_SATZ, z. B.
    Programmierung), sonst wie bisher der Maschinenstundensatz."""
    sid = (schritt or {}).get("satz") or SCHRITT_SATZ.get(name) or SATZ_MASCHINE
    if sid == SATZ_MASCHINE:
        return sid, _n(zb["maschine"].get("stundensatz"))
    return sid, _n(zb["saetze"].get(sid))


def zeit_text(minuten):
    """Zeit für die Anzeige: '45 s', '12,5 min', '2 h 05 min'."""
    if not isinstance(minuten, (int, float)):
        return ""
    if minuten < 1:
        return f"{zahl(minuten * 60, 0)} s"
    if minuten < 60:
        return f"{zahl(minuten, 1)} min"
    h, m = divmod(round(minuten), 60)
    return f"{h} h {m:02d} min"


def einstellungen_angebot(kopf, einst):
    """Einstellungen mit den Kalkulationswerten des Angebots (angebot.KALKULATION); leere Werte im Angebot
    lassen den Wert der Einstellungen stehen. Prozentwerte des Angebots werden zu Anteilen. Mindestauftragswert
    im Angebot ausgeschaltet (mindestpreis_anwenden = nein): Mindestpreis 0."""
    from .angebot import KALK_PROZENT, KALKULATION
    out = dict(einst)
    for f in KALKULATION:
        w = (kopf or {}).get(f.name)
        if isinstance(w, (int, float)) and not isinstance(w, bool):
            out[f.name] = w / 100 if f.name in KALK_PROZENT else w
    if _n((kopf or {}).get("mindestwert")) > 0:      # Mindestauftragswert des Kunden (G7) statt der Einstellung
        out["mindestpreis"] = _n(kopf["mindestwert"])
    if (kopf or {}).get("mindestpreis_anwenden") == "nein":
        out["mindestpreis"] = 0
    if isinstance((kopf or {}).get("gewinn"), (int, float)):
        out["gewinn_bis_1"] = 0         # eigener Gewinn des Angebots: kein gestaffelter Gewinn
    return out


def konturen_anzahl(p):
    """Innenkonturen einer Position: Einträge der Konturliste ohne Anfangs- und Endschnitt (die Enden stehen seit
    0.5.7 mit in den Konturklassen, zählen aber nicht als Innenkontur); ohne Konturliste klein + mittel + groß."""
    liste = konturen_lesen(p.get("konturen"), True)
    if liste:
        return sum(1 for a, _, _ in liste if not a)
    return int(sum(_n(p.get(n)) for n in ("klein_n", "mittel_n", "gross_n")))


def programmier_zeit(p, einstellungen, wiederholt=False):
    """Programmierzeit einer Position [min] und ob sie von Hand eingetragen ist: Spalte Programmierzeit der Position,
    sonst Grundzeit je Position + Zeit je Innenkontur × Anzahl Innenkonturen (Einstellungen bzw. Angebot).
    (None, False) = verschicktes Angebot vor 0.8.22, das mit seinem festgeschriebenen Betrag je Position rechnet."""
    if not _leer(p.get("prog_zeit")):
        return _n(p["prog_zeit"]), True
    # Wiederholteil (gleich, aus beauftragtem Angebot): das Programm gibt es schon, nur Laden und Prüfen
    # (Prüfung Kalkulationsbasis 3, Patrick 02.11.2026); Einstellung leer = volle Programmierzeit
    if wiederholt and _zahl(einstellungen.get("programmierung_wiederholteil")):
        return _n(einstellungen["programmierung_wiederholteil"]), False
    grund = einstellungen.get("programmierung_zeit")
    if not _zahl(grund):
        return None, False
    return (_n(grund) + _n(einstellungen.get("programmierung_kontur")) * konturen_anzahl(p)
            + _n(einstellungen.get("programmierung_ende")) * kalk_mehr.schraege_enden(p)), False     # CALC-020


def teil_gleich_schluessel(p):
    """Gleiches Teil für die Programmierung (Plan Kalkulation A3): Artikel-Nr. + Profil + Werkstoff + Länge +
    Schneidweg + Einstiche + Konturen; None ohne Artikel-Nr."""
    art = str(p.get("artikel") or "").strip()
    if not art:
        return None
    return (art, p.get("profil_id"), p.get("werkstoff_id"), round(_n(p.get("laenge")), 1),
            round(_n(p.get("schneidweg")), 1), _n(p.get("einstiche")), str(p.get("konturen") or ""))


def programmierung_gleich(positionen, prog_zeit, einstellungen):
    """A3: Steht dasselbe Teil (teil_gleich_schluessel) in mehreren Positionen mit Stückzahl, zählt die Programmierzeit
    einmal (die größte der Gruppe) und wird nach Stückzahl auf die Positionen verteilt; prog_zeit wird angepasst.
    Von Hand eingetragene Zeiten, Musterteile und Einstellung programmierung_gleich = nein bleiben je Position.
    Ergebnis: Anzahl der
    Positionen, die eine Programmierung mit anderen teilen."""
    if (einstellungen or {}).get("programmierung_gleich", "ja") == "nein":
        return 0
    gruppen, frei = {}, []
    for i, (m, hand) in prog_zeit.items():
        if m is None or hand or _n(positionen[i].get("stueck")) <= 0 or ist_muster(positionen[i]):
            continue            # Musterteile rechnen ihre Programmierung wie bisher für sich (Abruf, Musterkosten)
        frei.append(i)
        schl = teil_gleich_schluessel(positionen[i])
        gruppen.setdefault(schl if schl is not None else ("einzeln", i), []).append(i)
    # GEO-013 (Plan Phase 3 und 4): Spiegelteile (links/rechts) teilen ein Programm – ihre Gruppen zusammenlegen
    from . import spiegel
    gruppe_von = {i: schl for schl, liste in gruppen.items() for i in liste}
    for i, j, _ in spiegel.paare(positionen, frei):
        gi, gj = gruppe_von[i], gruppe_von[j]
        if gi != gj:
            for x in gruppen.pop(gj):
                gruppe_von[x] = gi
                gruppen[gi].append(x)
    n = 0
    for liste in gruppen.values():
        if len(liste) < 2:
            continue
        ges = max(prog_zeit[i][0] for i in liste)
        stueck = sum(_n(positionen[i].get("stueck")) for i in liste)
        for i in liste:
            prog_zeit[i] = (ges * _n(positionen[i].get("stueck")) / stueck, False)
        n += len(liste)
    return n


def _zusatz_umlegen(positionen, aktiv, laser, k, tabellen, kopf=None):
    """Zusatzarbeiten je Position (Teil von kalkulation): Beträge je Teil mit Mindestbetrag je Zusatzarbeit und
    Angebot (anteilig angehoben) und €/Angebot einmal je Angebot, auf die Teile umgelegt. Ergebnis {Index: [Einträge
    mit 'teil']}."""
    zus = {i: zusatz_werte(positionen[i], k, tabellen, kopf) if i in laser else [] for i in aktiv}
    zusatz_mehr.staffeln_anwenden(zus, positionen, aktiv)        # CALC-008 Preisstaffel nach Menge im Angebot
    zusatz_mehr.eintrag_staffeln_anwenden(zus, positionen, aktiv)  # Preisstaffel am Eintrag (16.12.2026)
    zus_summe, zus_teile, zus_pauschal, zus_mindest = {}, {}, {}, {}
    for i in aktiv:
        c = _n(positionen[i].get("stueck"))
        for e in zus[i]:
            zus_summe[e["name"]] = zus_summe.get(e["name"], 0.0) + e["betrag"] * c
            zus_teile[e["name"]] = zus_teile.get(e["name"], 0) + c
            # ein Mindestbetrag je Zusatzarbeit und Angebot, auch wenn Positionen verschiedene Preisstände haben
            zus_mindest[e["name"]] = max(zus_mindest.get(e["name"], 0.0), e["mindest"])
            if e["art"] == "€/Angebot" and c:          # einmal je Angebot: der höchste Betrag gilt
                zus_pauschal[e["name"]] = max(zus_pauschal.get(e["name"], 0.0), e["pauschal"])
    for i in aktiv:                   # Mindestbetrag je Angebot: anteilig anheben
        for e in zus[i]:
            e["mindest"] = zus_mindest[e["name"]]
            if e["art"] == "€/Angebot":               # pauschal je Angebot: auf die Teile umgelegt
                n = zus_teile[e["name"]]
                e["teil"] = max(zus_pauschal.get(e["name"], 0.0), e["mindest"]) / n if n else 0.0
            elif e["art"] == "s/Stück" or e["mindest"] <= 0 or not zus_teile[e["name"]]:
                e["teil"] = e["betrag"]
            elif zus_summe[e["name"]] <= 0:
                e["teil"] = e["mindest"] / zus_teile[e["name"]]
            else:
                e["teil"] = e["betrag"] * max(1.0, e["mindest"] / zus_summe[e["name"]])
    # Plan X5: Rüstzeit je Los einmal je Angebot, Position oder Abmessung, auf die Teile der Gruppe umgelegt
    gruppen = {}
    for i in aktiv:
        c = _n(positionen[i].get("stueck"))
        for e in zus[i]:
            r = e.get("ruesten") or {}
            if r.get("min") and c:
                schl = (e["name"], {"Position": i, "Abmessung": abm_schluessel(positionen[i])}.get(r["bezug"]))
                g = gruppen.setdefault(schl, [0.0, 0.0, 0.0])
                g[0], g[1], g[2] = max(g[0], r["eur"]), max(g[1], r["min"]), g[2] + c
    for i in aktiv:
        c = _n(positionen[i].get("stueck"))
        for e in zus[i]:
            r = e.get("ruesten") or {}
            e["ruest_teil"], e["ruest_s_teil"] = 0.0, 0.0
            if r.get("min") and c:
                schl = (e["name"], {"Position": i, "Abmessung": abm_schluessel(positionen[i])}.get(r["bezug"]))
                eur, mi, n = gruppen[schl]
                e["ruest_teil"], e["ruest_s_teil"] = eur / n, mi * 60 / n
                e["teil"] += e["ruest_teil"]
                if not e["fremd"]:
                    e["arbeit_s"] = _n(e.get("arbeit_s")) + e["ruest_s_teil"]
    zusatz_mehr.fracht_umlegen(zus, positionen, aktiv)           # CALC-016 Fracht der Fremdleistung
    return zusatz_mehr.fix_umlegen(zus, positionen, aktiv)       # Fixanteil je Auftrag (16.12.2026)


def zusatz_aufteilung(zus):
    """Zusatzarbeiten einer Position je Teil (Einträge aus _zusatz_umlegen): dict(ruesten, personal, maschine) [€],
    ohne Fremdleistungen (deren Rüsten bleibt in der Fremdleistung); Zeitart leer zählt weder zu Personal noch zu Maschine (nicht zugeordnet)."""
    eigen = [e for e in zus or () if not e.get("fremd")]
    return dict(ruesten=sum(_n(e.get("ruest_teil")) for e in eigen),
                personal=sum(e["teil"] for e in eigen if e.get("zeitart") == "Personal"),
                maschine=sum(e["teil"] for e in eigen if e.get("zeitart") == "Maschine"))


def _rest_je_teil(stangen):
    """Phase 6 G1 (Patrick 16.11.2026): je Teil-Referenz die mittlere Restlänge der Stange [mm], während das Teil
    geschnitten wird (Stangenlänge − Anfang des Teils; die Stange wird von vorn abgearbeitet)."""
    rest = {}
    for s in stangen:
        for t in s["teile"]:
            if t.get("von") is not None:
                rest.setdefault(t["ref"], []).append(max(_n(t.get("laenge")), _n(s["stange"]) - _n(t["von"])))
    return {r: sum(v) / len(v) for r, v in rest.items() if v}


def _mit_rest(p, rest_mm):
    return dict(p, _rest_mm=rest_mm) if rest_mm else p


def _eingespart(stangen):
    """Je Teil-Referenz [Anzahl, eingespart mm, eingesparte Einstiche] aus dem Schnittplan (Teil von kalkulation)."""
    eingespart = {}
    for s in stangen:
        for t in s["teile"]:
            e = eingespart.setdefault(t["ref"], [0, 0.0, 0])
            e[0] += 1
            e[1] += t["eingespart_mm"]
            e[2] += t["eingespart_e"]
    return eingespart


def faktor_laserzeit(einst):
    """Faktor auf die berechnete Laserzeit (Einstellung bzw. Angebotskopf, Patrick 16.11.2026 3a); 1,0 ohne Wert."""
    w = (einst or {}).get("faktor_laserzeit")
    return float(w) if _zahl(w) and w > 0 else 1.0


def programm_laserzeit(p, einst=None):
    """Zeiten je Teil aus dem Maschinenprogramm (positionen.step_merkmale['programm'], TRUMPF-LST) als (Laser an [s],
    Einstiche enthalten, Verfahren [s] oder None) oder None (keine Programmzeit, Einstellung trumpf_zeit = nein bzw.
    ganz, Schneidzeit von Hand). Laser an = Zeit mit Laserleistung > 0, Verfahren = ohne Strahl (Achswege, Drehen,
    Ecken); hat die Maschine das Teil gemessen, gilt die gemessene Zeit (beide Anteile im Verhältnis). Patrick
    24.11.2026: „Laserzeit als reine Laserzeit nutzen und die restlichen Werte dazurechnen wie jetzt auch“; „wenn noch
    andere Zeiten in der LST enthalten sind, diese auch übernehmen und nur das dazurechnen, was fehlt“."""
    if not _leer(p.get("zeit_manuell")) or str((einst or {}).get("trumpf_zeit") or "ja") in ("nein", "ganz"):
        return None
    m = p.get("step_merkmale")
    if not m or "programm" not in str(m):
        return None
    try:
        d = ((json.loads(m) if isinstance(m, str) else m) or {}).get("programm") or {}
        s = float(d.get("laser_an_s") or 0)
        v = float(d["verfahren_s"]) if _zahl(d.get("verfahren_s")) and d["verfahren_s"] >= 0 else None
        g = float(d.get("gemessen_s") or 0)
    except (TypeError, ValueError, AttributeError):
        return None
    if s <= 0:
        return None
    if g > 0:                      # gemessen an der Maschine: Anteile laut Programm, Summe gemessen
        f = g / (s + (v or 0.0))
        s, v = s * f, (v * f if v is not None else None)
    return s, str((einst or {}).get("programmzeit_einstiche") or "enthalten") != "eigen", v


def laser_aus_programm(anteile, laser_s, einstiche_enthalten=False, verfahren_s=None):
    """Zeitanteile mit den Zeiten des Programms: die Laser-an-Zeit ersetzt Schneiden (groß/mittel/klein, Gravur, 3D,
    Abfall) und Ecken, verteilt nach den berechneten Anteilen; die Verfahrzeit des Programms (ohne Strahl) ersetzt
    Verfahren und Drehen. Was das Programm nicht enthält (Nebenzeit, Messen, Entnahme, Beladen), bleibt berechnet.
    Einstiche: in der Laser-an-Zeit enthalten (Einstichzeit 0) oder eigener Posten (Laser-an-Zeit minus berechnete
    Einstichzeit)."""
    neu = dict(anteile)
    ersetzt = BAUSTEINE["schneiden"] + BAUSTEINE["ecken"] + (BAUSTEINE["einstechen"] if einstiche_enthalten else ())
    rein = max(0.0, laser_s - (0.0 if einstiche_enthalten else _n(anteile.get("einstiche"))))
    _verteilen(neu, anteile, [n for n in ersetzt if n != "einstiche"], rein, "gross")
    if einstiche_enthalten and "einstiche" in neu:
        neu["einstiche"] = 0.0
    if verfahren_s is not None:
        _verteilen(neu, anteile, list(BAUSTEINE["bewegen"]), verfahren_s, "anfahren")
    return neu


def _verteilen(neu, alt, namen, summe, rest):
    """summe auf die Anteile namen verteilen (nach ihren berechneten Werten in alt, ohne Werte alles auf rest)."""
    basis = sum(_n(alt.get(n)) for n in namen)
    for n in namen:
        if n in neu:
            neu[n] = 0.0
    if basis > 0:
        for n in namen:
            if _n(alt.get(n)) > 0:
                neu[n] = summe * _n(alt[n]) / basis
    else:
        neu[rest] = summe


def _laserzeit(p, w, kopf, k, tabellen, ein, zus, pruefzeit_anbau, f_laser=1.0):
    """Laserzeit eines Rohrlaserteils (Teil von kalkulation): Schneiddaten, Zeitanteile, Einsparung gemeinsamer
    Schnitte (ein = [Anzahl, eingespart mm, eingesparte Einstiche] aus dem Schnittplan) und Laserzeit netto je Teil oz
    [s] mit Zusatzzeiten (s/Stück) und Prüfzeit der Anbauteile; manuelle Schneidzeit ersetzt die berechnete.
    f_laser: Faktor Laserzeit (Hochrechnung) auf die berechnete Zeit nach Abzug gemeinsamer Schnitte; nicht auf
    die Schneidzeit von Hand, Zusatz- und Prüfzeiten und nicht auf das Schneidgas (rechnet nach Düse und Druck)."""
    c = _n(p.get("stueck"))
    t = _schneidzeit_teile(p, kopf, w["wand_schneiden"], tabellen, k)
    sd, (h, i_, j, kv, l), d3, ez, ta = t["sd"], t["vorschuebe"], t["d3"], t["ez"], t["ta"]
    mz = sum(t["anteile"].values()) if t["anteile"] else None
    anteile = t["anteile"] or {}
    prog = programm_laserzeit(p, (tabellen or {}).get("einstellungen"))
    if prog is not None and anteile:      # Laserzeit aus dem Maschinenprogramm (Patrick 24.11.2026)
        anteile = laser_aus_programm(anteile, *prog)
        mz = sum(anteile.values())
    if h is None or c == 0 or not h:
        nz = 0
    else:
        nz = (60 * ein[1] / ende_vorschub(p, (h, i_, j), kontur_regel(maschine(kopf, k), w["wand_schneiden"]))
              + ein[2] * einstiche_ende(w["profilform"]) * (l + ta) + ein[2] * _n((ez or {}).get("je_ende"))) / c
    manuell = not _leer(p.get("zeit_manuell"))
    zeit_extra = sum(e["zeit"] for e in zus)
    # Prüfzeit je Teil mit unsicher erkannten Anbauteilen (Einstellung, min): eigener Zeitanteil der Laserzeit
    pruef = 60 * pruefzeit_anbau if pruefzeit_anbau and not _leer(p.get("anbauteile")) and \
        anbau.pruefteil(anbau.lesen(p["anbauteile"])) else 0.0
    if manuell:
        oz = _n(p["zeit_manuell"]) + zeit_extra + pruef
    else:
        oz = (None if mz is None and not zeit_extra and not pruef
              else max(0, _n(mz) - nz) * _n(f_laser) + zeit_extra + pruef)
    # Zeit mit Schneidgas: Schneidzeit ohne Anfahren und Nebenzeit, gemeinsame Schnitte abgezogen (manuell: die Zeit)
    if manuell:
        gas_s = _n(p["zeit_manuell"])
    else:
        nz_gas = nz - (ein[2] * einstiche_ende(w["profilform"]) * ta / c if c and h else 0)
        gas_s = max(0.0, _n(mz) - nz_gas - sum(_n(anteile.get(n)) for n in OHNE_GAS))
    return dict(sd=sd, wand=w["wand_schneiden"], vorschuebe=(h, i_, j, kv, l), mz=mz, d3=d3, ez=ez, anteile=anteile, ein=ein, nz=nz,
                manuell=manuell, zeit_extra=zeit_extra, pruef=pruef, oz=oz, gas_s=gas_s, dyn=t.get("dyn", False),
                einstiche_abfall=_n(t.get("einstiche_abfall")),
                f_laser=1.0 if manuell else _n(f_laser))


def abm_schluessel(p):
    """Abmessung einer Position für Rüsten je Abmessung: Profil-ID, bei Musterteilen (Profil-ID, 'Muster'), denn
    sie laufen getrennt von der Serie und werden eigens gerüstet (Patrick 28.10.2026, F4 a)."""
    pid = p.get("profil_id")
    m = p.get("maschine")
    if not _leer(m):        # MACH-006: abweichende Maschine wird eigens gerüstet (kalkulation leert gleiche Maschine)
        return (pid, MUSTER, f"Maschine {m}") if ist_muster(p) else (pid, f"Maschine {m}")
    return (pid, MUSTER) if ist_muster(p) else pid


def wiederholt_ids(kopf):
    """Positions-IDs, die als Wiederholteil mit vorhandenem Programm vermerkt sind (Kopffeld wiederholt, JSON-Liste;
    das Angebotsfenster setzt sie aus den Wiederholteilen: gleich und aus einem beauftragten Angebot)."""
    w = (kopf or {}).get("wiederholt")
    if isinstance(w, (list, tuple, set)):
        return {int(x) for x in w}
    try:
        return {int(x) for x in json.loads(w)} if w else set()
    except (TypeError, ValueError):
        return set()


def abm_profil(schl):
    """Profil-ID zu einem abm_schluessel."""
    return schl[0] if isinstance(schl, tuple) else schl


def _muster_umlegen(zeilen, positionen, kopf, skonto, ab=None):
    """Musterteile (Patrick 28.10.2026, Plan „Musterteile im Angebot“, alle a): Musterpositionen sind voll gerechnet
    (Material nach Länge, eigenes Rüsten, Programmierung, Zusatzarbeiten, Zukaufteile), stehen aber mit Preis 0 im
    Angebot. Ihr Verkaufswert (Selbstkosten + Gewinn, Zukaufteile nur mit Aufschlag, Fracht, Skonto) wird nach den
    Selbstkosten auf die Serienpositionen umgelegt (F1 a, F2 a, F3 a); mit „eigene Zeile Musterkosten“ im Kopf
    oder ohne Serienposition bleibt die Serie unverändert und der Betrag steht als „Musterkosten einmalig“ im
    Angebot. Summe des Angebots und Gewinn bleiben gleich. Ändert zeilen; Ergebnis: dict(betrag, ware (ohne Fracht
    nach Skonto), einmalig, zeile, ohne_serie, positionen). Je Serienposition die Anteile je Teil (muster_selbst_teil
    mit Gewinn, muster_zukauf_teil ohne, muster_fracht_teil) für die Staffeln, bei eigener Zeile als
    muster_getrennt_*.
    ab (Abruf-Angebot, 5a): je Serienposition nur der Anteil Stückzahl ÷ Jahresmenge (abruf.anteil), der Rest
    verteilt sich auf die übrigen Abrufe des Jahres; umgelegt = Betrag, der in diesem Angebot steckt."""
    muster = [i for i, z in enumerate(zeilen) if z and ist_muster(positionen[i]) and z["stueck"]]
    if not muster:
        return dict(betrag=0.0, ware=0.0, einmalig=0.0, zeile=False, ohne_serie=False, positionen=[], umgelegt=0.0)
    serie = [i for i, z in enumerate(zeilen) if z and i not in muster and z["stueck"] and z["selbst_position"] > 0]
    gewicht = sum(zeilen[i]["selbst_position"] for i in serie)
    betrag = sum(zeilen[i]["preis_position"] for i in muster)
    selbst = sum(zeilen[i]["selbst_position"] for i in muster)
    zk = sum(_n(zeilen[i].get("zukauf_teil")) * zeilen[i]["stueck"] for i in muster)
    fr = sum(_n(zeilen[i].get("fracht_teil")) * zeilen[i]["stueck"] for i in muster)
    mg = sum(_n(zeilen[i].get("gewinn_mat_teil")) * zeilen[i]["stueck"] for i in muster)     # Material (Gewinn 8)
    zeile = kopf.get("muster_darstellung") == MUSTER_ZEILE or not serie or gewicht <= 0
    for i in muster:
        z = zeilen[i]
        z.update(muster="ja", muster_preis_teil=z["preis_teil"], muster_preis_position=z["preis_position"],
                 muster_fracht_teil=z["fracht_teil"], preis_teil=0.0, preis_position=0.0, fracht_teil=0.0)
    umgelegt = 0.0
    for i in serie:
        z = zeilen[i]
        a, c = z["selbst_position"] / gewicht, z["stueck"]
        if ab and not zeile:
            a *= abruf.anteil(positionen[i], ab)
        anteile = dict(selbst_teil=(selbst - zk) * a / c, zukauf_teil=zk * a / c, fracht_teil=fr * a / c,
                       mat_teil=mg * a / c)
        if zeile:
            z.update({f"muster_getrennt_{n}": w for n, w in anteile.items()})
            continue
        plus = betrag * a / c
        umgelegt += plus * c
        z.update({f"muster_{n}": w for n, w in anteile.items()})
        z.update(muster_teil=plus, preis_teil=z["preis_teil"] + plus, preis_position=(z["preis_teil"] + plus) * c,
                 fracht_teil=z["fracht_teil"] + anteile["fracht_teil"])
    return dict(betrag=betrag, ware=betrag * (1 - skonto) - fr, einmalig=betrag if zeile else 0.0, zeile=zeile,
                ohne_serie=not serie or gewicht <= 0, positionen=muster, umgelegt=umgelegt)


def gewinn_stufen(einst):
    """Gestaffelter Gewinn (Patrick 29.10.2026 „Gewinn in 4 oder 5 Stufen … bis Preis x soviel %“): [(bis €, Anteil)],
    die letzte Stufe mit bis = None; [] = aus (Grenze 1 leer oder 0, Vorgabe), dann gilt der feste Gewinn. Grenzen
    gelten der Reihe nach, solange sie steigen; die Stufe danach gilt für alles darüber."""
    e = einst or {}
    out = []
    for i in range(1, GEWINN_STUFEN):
        bis = _n(e.get(f"gewinn_bis_{i}"))
        if bis <= 0 or (out and bis <= out[-1][0]):
            break
        out.append((bis, _n(e.get(f"gewinn_satz_{i}"))))
    if out:
        out.append((None, _n(e.get(f"gewinn_satz_{len(out) + 1}"))))
    return out


def gewinn_gestaffelt(basis, stufen):
    """Gewinn [€] auf die Gewinnbasis (Selbstkosten des Angebots bzw. der Staffelstufe ohne Zukaufteile) nach den
    Stufen: Satz der Stufe, in die die Basis fällt. Preisboden: ein teurerer Auftrag wird nie billiger als einer an
    der oberen Grenze einer niedrigeren Stufe (Basis + Gewinn ≥ Grenze × (1 + Satz) jeder tieferen Stufe)."""
    if not stufen or basis <= 0:
        return 0.0
    boden = 0.0
    for bis, satz in stufen:
        if bis is None or basis <= bis:
            return max(basis * satz, boden - basis)
        boden = max(boden, bis * (1 + satz))
    return 0.0


def kalkulation(kopf, positionen, ergebnis, k, tabellen, einstellungen):
    """Kalkulation wie _kalkulation; mit gestaffeltem Gewinn (gewinn_stufen) zuerst die Gewinnbasis des ganzen Angebots
    (Lauf mit Gewinn 100 %), dann derselbe Satz für alle Positionen: Gewinn der Stufe ÷ Basis.

    Wiederherstellung (Master-Prompt Rechenkerne 21.11.2026): bricht die Rechnung mit einem Fehler ab, kann ein
    beschädigter Zwischenstand (Merker, Angebots-Cache) die Ursache sein. Dann einmal ohne alle Merker neu rechnen;
    gelingt das, gilt dieses Ergebnis (Protokoll und Diagnose vermerken es), sonst wird der Fehler weitergegeben."""
    # MACH-006: Maschine der Position gleich der des Kopfs zählt wie leer (gleiche Gruppen, gleiches Rüsten)
    if any(not _leer(p.get("maschine")) and not maschine_abweichend(p, kopf) for p in positionen if p):
        positionen = [dict(p, maschine=None) if p and not _leer(p.get("maschine")) and not maschine_abweichend(p, kopf)
                      else p for p in positionen]
    # Fertigungsvariante ohne Oberfläche (bg_prozess, 01.12.2026): Einzelteile ohne Oberflächen-Zusatzarbeiten
    positionen = bg_prozess.teile_angleichen(positionen, tabellen)
    try:
        return _kalkulation_gemerkt(kopf, positionen, ergebnis, k, tabellen, einstellungen)
    except Exception as ex:     # noqa: BLE001 – einmal ohne Merker wiederholen, dann weitergeben
        erster = ex
    from . import protokoll
    text = f"{type(erster).__name__}: {erster}"
    diagnose.fehlgeschlagen("Kalkulation (abgebrochen)", text)
    protokoll.warnung(f"Kalkulation abgebrochen ({text}); neuer Versuch ohne Merker")
    _KALK_MERK.leeren()
    rechenmerker.alle_leeren()
    try:
        erg = _kalkulation_messen(kopf, positionen, ergebnis, k, tabellen, einstellungen, None)
    except Exception:
        raise erster from None
    protokoll.warnung("Kalkulation ohne Merker gelungen (beschädigter Zwischenstand verworfen)")
    return erg


# C-2026-009 Phase 3 (Patrick 11.12.2026, B-03): Kopffelder, die die Kalkulation (rechnen.py und die Module, die sie
# rechnen) nie liest – Änderungszeit, Kennzahlen der Liste, gespeicherte Staffelpreise, Versandeintrag und Vorgang
# des Angebots-PDF, Zeitpunkte der Optimierung und der Snapshot der Preisbasis (er wirkt nur über k und tabellen,
# die im Schlüssel stehen). Vorher rechnete das Angebots-PDF nach dem Festschreiben alles neu, obwohl die Preise
# dieselben blieben (tests/test_berechnungssteuerung_1112.py: andere Werte, Zahl für Zahl gleich).
KOPF_OHNE_KALKULATION = ("geaendert", "vk_am", "vk_netto", "vk_gewinn", "staffelpreise", "versand", "vorgang",
                         "optimiert_am", "optimiert_erstmals", "preisbasis")


def _kopf_kalkulation(kopf):
    """Kopf für den Schlüssel der Kalkulation (ohne KOPF_OHNE_KALKULATION)."""
    if type(kopf) is not dict:
        return kopf
    return {n: w for n, w in kopf.items() if n not in KOPF_OHNE_KALKULATION}


def _kalkulation_gemerkt(kopf, positionen, ergebnis, k, tabellen, einstellungen):
    # Gleiche Eingaben (Inhalt), dieselben Stammdaten und derselbe Tag: das Ergebnis von eben als eigene Kopie
    # (Stabilität 18.11.2026: Automatik, Terminplan und Maschinenvergleich rechneten dieselbe Kalkulation erneut)
    try:
        text = repr((_kopf_kalkulation(kopf), positionen, ergebnis, einstellungen))
    except Exception:           # noqa: BLE001 – ohne Darstellung: rechnen wie bisher
        text = None
    if text is None or " at 0x" in text:
        return _kalkulation_messen(kopf, positionen, ergebnis, k, tabellen, einstellungen, text)
    import datetime
    try:            # Stammdaten, die die Rechnung liest, falls jemand sie im selben Objekt ändert (sonst nur id)
        stamm = _stamm_gelesen(k, tabellen, positionen)
    except Exception:           # noqa: BLE001 – ohne Stammdaten-Prüfung: rechnen wie bisher
        return _kalkulation_messen(kopf, positionen, ergebnis, k, tabellen, einstellungen, text)
    schl = (text, stamm, id(k), id(tabellen), datetime.date.today().toordinal())
    wert = _KALK_MERK.holen(schl, lambda: (k, tabellen, _kalkulation_dauer(kopf, positionen, ergebnis, k, tabellen,
                                                                            einstellungen, text)))
    return kopie(wert[2])


def _kalkulation_dauer(kopf, positionen, ergebnis, k, tabellen, einstellungen, text):
    """Angebots-Cache (Patrick 19.11.2026): die Kalkulation des Angebots über den Programmstart hinaus. Schlüssel
    wie beim Merker oben, aber mit dem vollen Inhalt aller Stammdaten (auch Preise) statt der Objekte."""
    import datetime
    aid = kopf.get("id") if isinstance(kopf, dict) else None
    stamm = stamm_pruefsumme(k, tabellen) if aid is not None else None
    if stamm is None:
        return _kalkulation_messen(kopf, positionen, ergebnis, k, tabellen, einstellungen, text)
    s = dauermerker.schluessel("kalkulation", dauermerker.pruefsumme(text), stamm, datetime.date.today().toordinal())
    return dauermerker.gemerkt("Kalkulation", s,
                               lambda: _kalkulation_messen(kopf, positionen, ergebnis, k, tabellen, einstellungen, text),
                               aid, pruefen=lambda w: type(w) is tuple and len(w) == 2)


def _kalkulation_messen(kopf, positionen, ergebnis, k, tabellen, einstellungen, text):
    with merker(), diagnose.messen("Kalkulation", (text, id(k), id(tabellen))):
        # gestaffelter Gewinn rechnet zweimal: Positionswerte, Schneiddaten, Stangenpreise nur einmal
        zeilen, summen = _kalkulation_gestaffelt(kopf, positionen, ergebnis, k, tabellen, einstellungen)
    # Ergebnisprüfung (Master-Prompt Rechenkerne 21.11.2026): NaN/∞ nie still übernehmen; ohne Befund unverändert
    from . import rechenpruefung
    rechenpruefung.pruefen(zeilen, summen)
    return zeilen, summen


# Supportpaket Patrick 19.11.2026 („Doppelte Rechnung prüfen“): mit 8 Einträgen und 10 s rechnete das Programm in
# 8,5 h 58 Kalkulationen mit genau denselben Eingaben noch einmal – Staffeln (je Stufe eine Kalkulation),
# Maschinenvergleich (je Maschine) und der Check nach der Pause verdrängten die Einträge bzw. kamen nach mehr als
# 10 s. Der Schlüssel enthält alle Eingaben, den Inhalt der gelesenen Stammdaten, die Stammdaten-Objekte und den Tag;
# die Rechnung liest nichts anderes (ohne Datenbank), ein längeres Gelten ändert also kein Ergebnis.
KALK_GILT_S = 600.0     # so lange gilt eine gemerkte Kalkulation (Stammdaten-Objekte bleiben festgehalten)
KALK_MERKEN = 32        # so viele Kalkulationen (Staffelstufen, Maschinen, Varianten) höchstens
_KALK_MERK = rechenmerker.Merker("Kalkulation (gleiche Eingaben)", KALK_MERKEN, gilt_s=KALK_GILT_S)


def _kalkulation_gestaffelt(kopf, positionen, ergebnis, k, tabellen, einstellungen):
    from . import preisschicht, zusatz_global      # letzte Preisschicht (Vorschläge 02.11.2026), ohne Einstellungen bitgleich
    stufen = gewinn_stufen(einstellungen)
    if not stufen:
        zeilen, summen = _kalkulation(kopf, positionen, ergebnis, k, tabellen, einstellungen)
        preisschicht.anwenden(kopf, positionen, zeilen, summen, k, tabellen, einstellungen)
        zusatz_global.anwenden(kopf, summen, einstellungen)    # allgemeine Zusatzarbeiten (23.11.2026), ohne Einträge bitgleich
        fracht_angebot.eigene_position(kopf, summen, einstellungen)   # Fracht 2.0: nur bei Umlage „eigene Position“
        return zeilen, summen
    # Basis ohne eigenen Gewinn auf Material (sonst stünde Material × Gewinn Material in der Basis)
    _, s1 = _kalkulation(kopf, positionen, ergebnis, k, tabellen, dict(einstellungen, gewinn=1.0, gewinn_material=None))
    basis = _n(s1.get("gewinn"))
    satz = gewinn_gestaffelt(basis, stufen) / basis if basis > 0 else stufen[0][1]
    zeilen, summen = _kalkulation(kopf, positionen, ergebnis, k, tabellen, dict(einstellungen, gewinn=satz))
    summen.update(gewinn_satz=satz, gewinn_gestaffelt=True, gewinn_stufen_basis=basis)
    preisschicht.anwenden(kopf, positionen, zeilen, summen, k, tabellen, dict(einstellungen, gewinn=satz))
    zusatz_global.anwenden(kopf, summen, einstellungen)
    fracht_angebot.eigene_position(kopf, summen, einstellungen)
    return zeilen, summen


def _kalkulation(kopf, positionen, ergebnis, k, tabellen, einstellungen):
    """Kalkulation je Position und Summen. Ergebnis: (zeilen, summen); zeilen[i] ist None für
    Positionen ohne Profil.

    Zusätzlich zu Material, Laserzeit, Gewinde, Rüsten und Zusatzarbeiten (fehlen die Einstellungen, ist alles 0):
    - Rüstzeit je Abmessung (Einstellung, min) für jede Abmessung (Profil-ID) mit Stückzahl, mit dem
      Maschinenstundensatz bewertet, umgelegt auf die Teile dieser Abmessung; zählt zu Rüsten und damit zu
      den Herstellkosten (mit Zuschlag Fertigung und Gewinn).
    - Pauschale je Abmessung (€), umgelegt auf die Teile dieser Abmessung, Angebotsaufschlag (€), umgelegt auf
      alle Teile, und Frachtkosten (fracht_angebot.wirksam: 0 bei 'keine Fracht' und 'im Artikelpreis enthalten'),
      je Stück oder nach Gewicht verteilt (fracht_angebot.anteile); gehen ohne Zuschläge in den Verkaufspreis ein.
    - Programmierung je Position mit Stückzahl: Programmierzeit (programmier_zeit: von Hand, sonst Grundzeit + Zeit
      je Innenkontur) × Stundensatz des Arbeitsschritts 'Programmierung' (Vorgabe Satz 'Programmierung'), bei
      verschickten Angeboten vor 0.8.22 der festgeschriebene Betrag je Position (programmierung_teil); umgelegt auf
      deren Stückzahl, ohne Zuschläge in den Verkaufspreis.
    - Gewinde mit festem Preis (Stammdaten Gewinde) zählen mit dem Preis statt mit der Zeit.
    - Schneidzeit manuell (Position) ersetzt die berechnete Laserzeit netto je Teil.
    - Zusatzarbeiten je Position: Beträge je Teil (€/kg, €/m², €/m, €/Stück) mit Zuschlag Fremdleistung bzw.
      Fertigung; liegt die Summe einer Zusatzarbeit im Angebot unter ihrem Mindestbetrag, wird sie anteilig
      angehoben. €/Angebot zählt einmal je Angebot (höchster Betrag der Positionen, mindestens der Mindestbetrag),
      umgelegt auf deren Teile. Zeiten (s/Stück) kommen zur Laserzeit, auch zur manuellen. Preis je Einheit aus
      dem Preisstand der Position, sonst aus den Stammdaten (zusatz_preis).
    - Zukaufteile je Position (positionen.zukauf mit Preisstand): Verbrauch = Menge je Teil × Stückzahl (bzw. Menge
      je Satz × Sätze = Stückzahl / Stück je Satz), gleiche
      Artikel mit gleichem Preisstand werden im Angebot zu einer Bestellung zusammengefasst (Staffel, Mindestmenge,
      VPE und Bezugskosten einmal; zukauf.rechnen). Einstandspreis + Aufschlag nach der Regel des Artikels gehen
      je Teil ohne Zuschläge und ohne Gewinn in den Verkaufspreis ein (der Aufschlag ersetzt beides).
    - Gewinn (gewinn_auf_selbstkosten): auf die Selbstkosten = Herstellkosten + Programmierung + Pauschale je Abmessung
      + Angebotsaufschlag + Zukaufteile (Einstand + Aufschlag); die Fracht kommt ohne Gewinn danach. Festgeschriebene
      Angebote vor dem 23.10.2026: Gewinn nur auf die Herstellkosten, alles andere ohne Gewinn danach.
    - Skonto aus dem Angebotskopf (%) wird eingerechnet: Verkaufspreis = Preis ohne Skonto / (1 − Skonto), so bleibt
      nach Abzug des Skontos der Preis ohne Skonto (Preis mit Gewinn).
    - Mindestpreis (Einstellung bzw. Angebot, netto): liegt der Verkaufspreis des Angebots darunter, werden alle
      Stückpreise anteilig angehoben (zeilen 'mindestpreis_teil', summen 'mindestpreis_anhebung')."""
    zb = zeitbasis(kopf, k, tabellen)
    satz_h = _n(zb["maschine"].get("stundensatz"))
    schritt = {z.get("schritt"): z for z in zb["schritte"]}
    satz = {n: _schritt_satz(zb, schritt.get(n), n) for n in SCHRITTE_FEST}     # vom Programm gerechnete Schritte
    s_laser, s_gew, s_rm, s_ra, s_sw = (satz[n][1] for n in ("Laser schneiden", "Gewinde", "Rüsten Maschine",
                                                             "Rüsten je Abmessung", "Stangenwechsel"))
    # Maschine je Position (MACH-006, Patrick 13.11.2026): Stundensätze, Schneiddaten, Rüsten Maschine und
    # Stangenwechsel der abweichenden Maschine (aktuelle Stammdaten); ohne abweichende Maschine wie bisher
    m_kopf = kopf.get("maschine")
    masch = maschinen_im_angebot(kopf, positionen)
    mehrere = len(masch) > 1
    zb_je, satz_je = {m_kopf: zb}, {m_kopf: tuple(satz[n][1] for n in ("Laser schneiden", "Gewinde", "Rüsten Maschine",
                                                                      "Stangenwechsel"))}
    for m_ in masch[1:]:
        zb_ = zb_je[m_] = zeitbasis(dict(kopf, maschine=m_), k, tabellen)
        schritt_ = {z.get("schritt"): z for z in zb_["schritte"]}
        satz_je[m_] = tuple(_schritt_satz(zb_, schritt_.get(n), n)[1]
                            for n in ("Laser schneiden", "Gewinde", "Rüsten Maschine", "Stangenwechsel"))

    def mid(p):
        return maschine_abweichend(p, kopf) or m_kopf
    stangen = ergebnis["stangen"] if ergebnis else []
    sw = stangen_werte(ergebnis, kopf, positionen, k, tabellen) if ergebnis else []
    zm, zf, gew = (_n(einstellungen.get(n)) for n in ("zuschlag_material", "zuschlag_fertigung", "gewinn"))
    eil = _n(einstellungen.get("eilzuschlag"))     # Eilzuschlag des Angebots auf die Fertigung (Vorschlag K2)
    zf += eil
    selbst_basis = gewinn_auf_selbstkosten(einstellungen)
    neu = neue_preisregeln(einstellungen)
    ruest = _n(zb["maschine"].get("ruestzeit"))
    wechsel, wechsel_sn = stangenwechsel_zeiten(zb["maschine"])
    n_lad, n_sn = beladungen(stangen), beladungen_sn(stangen)
    wechsel_s = wechsel * (n_lad - n_sn) + wechsel_sn * n_sn         # Stangen mit fester Naht: Stangenwechsel SN
    # Ausrichten asymmetrischer Profile, Laden von Hand unter dem Lademinimum (Plan ArTube-Unterlagen B5, A4)
    beladung_extra_s = zeit_zusatz.beladungen_s(stangen, maschine(kopf, k), k)
    wechsel_s += beladung_extra_s
    aktiv = [i for i, p in enumerate(positionen) if position_aktiv(p)]
    # Zukaufteil-Positionen (z. B. Bleche) tragen nur ihre Zukaufteile und die Fracht; Rüsten, Pauschalen,
    # Programmierung, Angebotsaufschlag und Arbeitsschritte verteilen sich auf die Rohrlaserteile
    laser = [i for i in aktiv if not kein_laserteil(positionen[i])]
    zk_pos = [i for i in aktiv if ist_zukaufteil(positionen[i])]
    # Schweißbaugruppen tragen nur ihre eigenen Leistungen (baugruppe.rechnen), ihre Teile sind eigene Positionen
    bg_pos = [i for i in aktiv if ist_baugruppe(positionen[i])]
    f8 = sum(_n(positionen[i].get("stueck")) for i in laser)
    if not f8:              # ohne Rohrlaserteile kein Rüsten der Maschine (Übersicht = Preis)
        ruest = 0
    # Musterteile laufen getrennt von der Serie (Patrick 28.10.2026, F4 a): ein Lauf mehr mit eigenem Rüsten der
    # Maschine und eigenem Rüsten je Abmessung (abm_schluessel)
    stk_laser = [i for i in laser if _n(positionen[i].get("stueck")) > 0]
    muster_laser = {i for i in laser if ist_muster(positionen[i])}
    laeufe = 2 if any(i in muster_laser for i in stk_laser) and any(i not in muster_laser for i in stk_laser) else 1
    # Rüsten wahlweise als fester Betrag (Patrick 26.10.2026): € je Angebot bzw. je Abmessung im Angebot statt
    # Minuten × Stundensatz. Die Rüstzeit folgt dann aus dem Betrag: € / Stundensatz × 60 (Patrick 27.10.2026:
    # „30 € … wird daraus keine Zeit berechnet“), damit Zeiten, Werkstattpapiere und Nachkalkulation sie kennen
    ruest_eur, ruest_abm_eur = (kopf.get(n) if _zahl(kopf.get(n)) else None
                                for n in ("ruesten_angebot_eur", "ruesten_abmessung_eur"))
    if ruest_eur is not None:
        ruest = _n(ruest_eur) / s_rm * 60 if s_rm and f8 else 0
    ruest_lauf = (ruest_eur if ruest_eur is not None else ruest / 60 * s_rm) if f8 else 0
    ruest_maschine = ruest_lauf * laeufe
    f7 = ruest_maschine + wechsel_s / 3600 * s_sw
    teile_abm = {}
    for i in laser:
        if _n(positionen[i].get("stueck")) > 0:
            pid = abm_schluessel(positionen[i])
            teile_abm[pid] = teile_abm.get(pid, 0) + _n(positionen[i]["stueck"])
    ruest_abm_min = (_n(einstellungen.get("ruesten_abmessung")) if ruest_abm_eur is None
                     else _n(ruest_abm_eur) / s_ra * 60 if s_ra else 0)
    ruest_abm = ruest_abm_min / 60 * s_ra if ruest_abm_eur is None else ruest_abm_eur     # € je Abmessung
    # Abmessungen mit gleicher Außenkontur, nur andere Wand (Prüfung Kalkulationsbasis 4): die erste mit voller
    # Rüstzeit, jede weitere mit 'Rüstzeit je Abmessung, nur Wand anders'; gleichmäßig auf diese Abmessungen verteilt
    wand_min = einstellungen.get("ruesten_abmessung_wand")
    wand_abm, wand_n, wand_gespart_min = {}, 0, 0.0
    if _zahl(wand_min) and ruest_abm_min > _n(wand_min):
        familien = {}
        for pid in teile_abm:
            pr_ = k.profile.get(abm_profil(pid)) or {}
            # RP- und Sonderprofile haben bei gleichem A/B eine eigene Kontur: nie eine Familie
            if pr_.get("form") and pr_.get("form") not in SONDERFORMEN and pr_.get("a") is not None:
                familien.setdefault((pr_.get("form"), pr_.get("a"), pr_.get("b"), isinstance(pid, tuple)), []).append(pid)
        for fam in familien.values():
            if len(fam) > 1:
                weniger = (len(fam) - 1) * (ruest_abm_min - _n(wand_min))       # Minuten weniger in der Familie
                wand_n += len(fam) - 1
                wand_gespart_min += weniger
                for pid in fam:
                    wand_abm[pid] = -weniger / len(fam) / 60 * s_ra
    # RP- und Sonderprofile: Rüstzuschlag der Maschine je Abmessung (Patrick 22.10.2026, F7 a), wie Rüsten je Abmessung
    ruest_sonder_min = _n(zb["maschine"].get("ruest_sonder"))
    sonder_abm = {pid: ruest_sonder_min / 60 * s_ra for pid in teile_abm
                  if (k.profile.get(abm_profil(pid)) or {}).get("form") in SONDERFORMEN} if ruest_sonder_min else {}
    # Wechsel der Profilform (Plan „Kalkulation und Berechnung verbessern“ B4, Patrick 29.10.2026): Rüstzuschlag der
    # Maschine je weiterer Profilform im Angebot (Spannbacken tauschen), gleichmäßig auf die Abmessungen umgelegt
    ruest_form_min = _n(zb["maschine"].get("ruest_form"))
    formen = {(k.profile.get(abm_profil(pid)) or {}).get("form") for pid in teile_abm} - {None, ""}
    n_formen = max(0, len(formen) - 1) if ruest_form_min else 0
    form_ges = n_formen * ruest_form_min / 60 * s_ra
    form_abm = form_ges / len(teile_abm) if form_ges else 0.0
    pausch_abm = _n(einstellungen.get("pauschale_abmessung"))
    # MAT-016: Werkszeugnis 3.1 je Abmessung, nur wenn das Angebot es verlangt; umgelegt wie die Pauschale
    zeugnis_abm = zeugnis_je_abmessung(kopf, einstellungen)
    pausch_abm += zeugnis_abm
    # Programmierung je Position mit Stückzahl, einmal je Angebot: Zeit × Stundensatz (verschickt vor 0.8.22: € je Pos.)
    s_prog = satz["Programmierung"][1]
    wdh = wiederholt_ids(kopf)       # Wiederholteile mit vorhandenem Programm (Prüfung Kalkulationsbasis 3)
    prog_zeit = {i: programmier_zeit(positionen[i], einstellungen, positionen[i].get("id") in wdh) for i in laser}
    prog_gleich = programmierung_gleich(positionen, prog_zeit, einstellungen)
    prog_pos = {i: (_n(positionen[i].get("stueck")) > 0) * (m * s_prog / 60 if m is not None
                                                             else _n(einstellungen.get("programmierung_teil")))
                for i, (m, _) in prog_zeit.items()}
    # Abruf-/Rahmenangebot (Patrick 30.10.2026, 2a): Programmierung einmalig auf die kleinste Jahresmenge, je Abruf
    # nur der Anteil Stückzahl ÷ Jahresmenge; Musterteile tragen sie voll (sie gehen als Ganzes in die Umlage)
    ab = abruf.daten(kopf)
    prog_voll = sum(prog_pos.values())
    if ab:
        prog_pos = {i: w if ist_muster(positionen[i]) else w * abruf.anteil(positionen[i], ab)
                    for i, w in prog_pos.items()}
    handling_m = _n(einstellungen.get("handling_beistellung"))      # € je m Kundenmaterial (Stangenlänge)
    pruefzeit_anbau = _n(einstellungen.get("pruefzeit_anbau"))      # min je Teil mit unsicher erkannten Anbauteilen
    f_laser = faktor_laserzeit(einstellungen)                       # Hochrechnung der Laserzeit (16.11.2026, 3a)
    zfl = _n(einstellungen.get("zuschlag_fremdleistung"))
    ausschuss = _n(einstellungen.get("ausschuss"))         # Anteil auf Material und Laserzeit (Plan B2)
    aus_f = ausschuss_faktor(einstellungen)                 # im Hundert: a ÷ (1 − a) (Prüfung Kalkulationsbasis 6)
    aus_regeln = str(einstellungen.get("ausschuss_regeln") or "")
    gm = gewinn_material(einstellungen)                     # Gewinn auf Material, None = wie Gewinn (8)
    zus = _zusatz_umlegen(positionen, aktiv, laser + zk_pos, k, tabellen, kopf)   # Zukaufteile: z. B. Sägen
    skonto = min(max(_n(kopf.get("skonto")), 0), 50) / 100
    aufschlag = _n(einstellungen.get("angebotsaufschlag")) if f8 else 0
    werte = [position_werte(p, kopf_von(p, kopf), k, tabellen) if i in aktiv else None for i, p in enumerate(positionen)]
    fracht, fracht_text, fracht_fehler = (fracht_angebot.betrag_angebot(kopf, positionen, werte)
                                          if f8 or any(_n(positionen[i].get("stueck")) for i in zk_pos + bg_pos)
                                          else (0, "", ""))
    fracht = fracht or 0
    fracht_je, fracht_hinweis, fracht_umlage = fracht_angebot.anteile(positionen, werte, fracht,
                                                                      fracht_angebot.umlage(kopf))
    fracht_eigen = (fracht_angebot.anteile(positionen, werte, fracht, fracht_angebot.NACH_GEWICHT)[0]
                    if fracht_umlage == fracht_angebot.EIGENE and fracht else None)   # Fracht 2.0: eigene Zeile
    weitere = weitere_schritte(zb, f8, n_lad, teile_abm,
                               sum(1 for i in laser if _n(positionen[i].get("stueck")) > 0))
    vorb = materialvorbereitung(zb, kopf, [positionen[i] for i in laser], stangen, k, tabellen)
    if vorb:                # Paket D: Auspacken/Bereitstellen je Material (ohne Verpackungsangabe: nichts, bitgleich)
        weitere = weitere + vorb
    blech_ids = set(tabellen.get("blech_artikel") or ())     # Aufschlag Bleche bzw. Zukaufteile des Angebots
    zk_gruppen, zk_je = zukauf.rechnen([((i, n), zukauf.mit_angebotsaufschlag(e, kopf, blech_ids),
                                         zukauf.bezugsmenge(e, positionen[i], _n(positionen[i].get("stueck"))))
                                        for i in aktiv for n, e in enumerate(zukauf.eintraege(positionen[i]))])
    eingespart = _eingespart(stangen)
    # Summanden je Stangengruppe einmal sammeln; summiert wird je Position wie bisher mit sum() in derselben
    # Reihenfolge (sum() rechnet Gleitkommazahlen genauer als fortlaufendes Addieren, so bleibt jeder Wert gleich)
    kosten_gr, meter_gr, laenge_gr, schrott_gr = {}, {}, {}, {}
    for s, x in zip(stangen, sw):
        g = gruppe_der_stange(s)
        kosten_gr.setdefault(g, []).append(x["kosten"])
        schrott_gr.setdefault(g, []).append(x.get("schrott") or 0.0)
        meter_gr.setdefault(g, []).append(s["stange"] / 1000)
    for x in (positionen[i] for i in aktiv):
        # C-2026-008 (C8-07): nur kalkulierte Positionen im Verteilschlüssel der Stangenkosten – eine übergebene
        # Alternativzeile senkte sonst das Material der Hauptpositionen (heute kein solcher Aufrufer; Reihenfolge wie
        # bisher, damit die Summen bitgleich bleiben)
        if not _leer(x.get("laenge")) and not _leer(x.get("stueck")):
            laenge_gr.setdefault(gruppe_von(x, kopf), []).append(_n(x.get("laenge")) * rohrstuecke(x))
    # Laserzeit je Teil vorab (Teil der Schleife unten): Rüsten Maschine verteilt sich nach Maschinenzeit
    rest = _rest_je_teil(stangen)     # Phase 6 G1: Restlänge der Stange beim Schneiden je Teil (Schnittplan)
    vorab = {i: _laserzeit(_mit_rest(positionen[i], rest.get(schluessel(positionen[i], i))), werte[i], kopf_von(positionen[i], kopf), k, tabellen, eingespart.get(schluessel(positionen[i], i),
                                                                                      [0, 0.0, 0]),
                           zus[i], pruefzeit_anbau, f_laser) for i in laser}
    rm_kosten = ruest_maschine          # Minuten × Stundensatz oder fester Betrag je Angebot
    if neu:     # Patrick 26.10.2026 (9a): Rüsten Maschine nach Maschinenzeit, Stangenwechsel nach Stangenanteil
        rm_teil = {}
        # je Lauf (Serie, Muster) sein Rüsten auf dessen Teile; ohne Muster ein Lauf mit allen Teilen wie bisher
        for lauf in ([vorab] if laeufe == 1 else [{i: v for i, v in vorab.items() if (i in muster_laser) == m_}
                                                 for m_ in (False, True)]):
            zeit_ges = sum(_n(v["oz"]) * _n(positionen[i].get("stueck")) for i, v in lauf.items())
            f8_l = sum(_n(positionen[i].get("stueck")) for i in lauf) if laeufe > 1 else f8
            rm_teil.update({i: (ruest_lauf * _n(v["oz"]) / zeit_ges if zeit_ges else (ruest_lauf / f8_l if f8_l else 0))
                            for i, v in lauf.items()})
        sw_gr = {}
        for gr_, n_ in ((gruppe_der_stange(s), s) for s in stangen):
            n_l, n_s = beladungen([n_]), beladungen_sn([n_])
            sw_gr[gr_] = sw_gr.get(gr_, 0.0) + (wechsel * (n_l - n_s) + wechsel_sn * n_s
                                                + zeit_zusatz.beladung_s(n_, maschine(kopf, k), k)) / 3600 * s_sw
    else:       # bis 25.10.2026: beides gleichmäßig je Teil
        rm_teil = {i: rm_kosten / f8 if f8 else 0 for i in laser}
        sw_gr = None
    if mehrere and neu:
        # Rüsten Maschine einmal je eingesetzter Maschine (Patrick 13.11.2026), je Maschine auf deren Teile nach
        # Maschinenzeit; Stangenwechsel je Stange mit den Zeiten und dem Satz ihrer Maschine
        rm_teil, sw_gr, ruest_maschine, ruest_min_ges, wechsel_s = {}, {}, 0.0, 0.0, 0.0
        for m_ in masch:
            mz_ = zb_je[m_]["maschine"]
            s_rm_, s_sw_ = satz_je[m_][2], satz_je[m_][3]
            block = {i: v for i, v in vorab.items() if mid(positionen[i]) == m_}
            stk_ = [i for i in block if _n(positionen[i].get("stueck")) > 0]
            if stk_:
                r_min = (_n(ruest_eur) / s_rm_ * 60 if s_rm_ else 0) if ruest_eur is not None else _n(mz_.get("ruestzeit"))
                r_lauf = ruest_eur if ruest_eur is not None else r_min / 60 * s_rm_
                mus_ = {i for i in stk_ if i in muster_laser}
                l_ = 2 if mus_ and len(mus_) < len(stk_) else 1
                ruest_maschine += r_lauf * l_
                ruest_min_ges += r_min * l_
                for lauf in ([block] if l_ == 1 else [{i: v for i, v in block.items() if (i in muster_laser) == m2}
                                                     for m2 in (False, True)]):
                    zeit_ges = sum(_n(v["oz"]) * _n(positionen[i].get("stueck")) for i, v in lauf.items())
                    f8_l = sum(_n(positionen[i].get("stueck")) for i in lauf)
                    rm_teil.update({i: (r_lauf * _n(v["oz"]) / zeit_ges if zeit_ges else (r_lauf / f8_l if f8_l else 0))
                                    for i, v in lauf.items()})
            w_, wsn_ = stangenwechsel_zeiten(mz_)
            for st_ in stangen:
                if (st_.get("maschine") or m_kopf) != m_:
                    continue
                n_l, n_s = beladungen([st_]), beladungen_sn([st_])
                t_ = w_ * (n_l - n_s) + wsn_ * n_s + zeit_zusatz.beladung_s(st_, k.maschinen.get(m_) or mz_, k)
                wechsel_s += t_
                gr_ = gruppe_der_stange(st_)
                sw_gr[gr_] = sw_gr.get(gr_, 0.0) + t_ / 3600 * s_sw_
        rm_teil.update({i: 0.0 for i in laser if i not in rm_teil})
        ruest, laeufe = ruest_min_ges, 1
        f7 = ruest_maschine + sum(sw_gr.values())
    zeilen = [None] * len(positionen)
    tab_gew = dict(tabellen, einstellungen=einstellungen)      # Gewindezeit mit den gültigen Einstellungen
    for i in aktiv:
        p = positionen[i]
        w = werte[i]
        c = _n(p.get("stueck"))
        if i in zk_pos:
            zeilen[i] = _zukaufteil_zeile(p, c, [zk_je[(i, n)] for n in range(len(zukauf.eintraege(p)))],
                                          fracht_je[i] if c else 0, skonto,
                                          satz_abweichung(p, positionen), gew=gew if selbst_basis else 0.0,
                                          zk_gewinn=not neu,
                                          zus=zus[i], zuschlaege=(zf, zfl),
                                          gewinde=blech_gewinde_preis(p, tabellen.get("gewinde") or (), kopf))
            if p.get("gewinde") and _blech_technik(p):
                # Gewinde eines Blechs schneiden wir selbst: Zeit für die Zeiten, Preis bleibt € je Stück
                zeilen[i]["gewindezeit"] = _gewinde_modul().zeit_teil(p, k, tab_gew, c)
            continue
        if i in bg_pos:
            zeilen[i] = _baugruppe_zeile(p, c, [zk_je[(i, n)] for n in range(len(zukauf.eintraege(p)))],
                                         fracht_je[i] if c else 0, skonto, (zf, zfl, gew), tabellen, zb["saetze"],
                                         selbst_basis, zk_gewinn=not neu,
                                         mengen=bg_mengen.je_knoten(baugruppe.lesen(p.get("baugruppe")), positionen, k))
            continue
        gr = gruppe_von(p, kopf)
        d = sum(kosten_gr.get(gr, ()))
        # Kundenmaterial: Handling je m der beigestellten Stangen der Gruppe (Prüfen, Einlagern, Transport;
        # Patrick 22.10.2026: €/m statt €/kg)
        dh = handling_m * sum(meter_gr.get(gr, ())) if beigestellt(p) else 0.0
        gesamt = sum(laenge_gr.get(gr, ()))
        e = _n(w["laenge_gesamt"]) / gesamt if gesamt else 0
        f = d * e / c if c else 0
        sch = sum(schrott_gr.get(gr, ())) * e / c if c else 0      # Schrotterlös des Verschnitts (Plan B5)
        hz = dh * e / c if c else 0
        # Abruf-Angebot mit bevorratetem Material (4b): Lagerzins auf das Material der Serie
        fl = f * ab["lagerzins"] if ab and not beigestellt(p) and not ist_muster(p) else 0.0
        v = vorab[i]
        if mehrere:         # Sätze der Maschine dieser Position (MACH-006)
            s_laser, s_gew, s_rm, s_sw = satz_je[mid(p)]
        sd, (h, i_, j, kv, l), mz = v["sd"], v["vorschuebe"], v["mz"]
        d3, anteile, ein, nz = v["d3"], v["anteile"], v["ein"], v["nz"]
        manuell, zeit_extra, pruef, oz = v["manuell"], v["zeit_extra"], v["pruef"], v["oz"]
        z = dict(pos=p.get("pos"), artikel=p.get("artikel"), stueck=c, material_gruppe=d, anteil=e,
                 material_teil=f, wand_stufe=sd["wand_bis"] if sd else None, gas=sd.get("gas") if sd else None,
                 # Herkunft der Schneiddaten-Zeile (nur Anzeige im Kalkulations-PDF)
                 sd_quelle=(None if not sd else "Werkstoff" if not _leer(sd.get("werkstoff_id"))
                            else f"Kategorie {sd.get('kategorie') or ''}".strip()),
                 sd_herkunft=(sd_herkunft(sd, v.get("wand")) or {}).get("text"),
                 sd_sicherheit=(sd_herkunft(sd, v.get("wand")) or {}).get("sicherheit"))
        z.update(vorschub_gross=h, vorschub_mittel=i_, vorschub_klein=j, vorschub_gravur=kv, einstechzeit=l)
        z.update({f"zeit_{n}": anteile.get(n) for n in ZEITANTEILE})
        if anteile:     # Anzeige: Gravur gesamt, die Anbauteile als 'davon'
            z["zeit_gravur"] = anteile["gravur"] + anteile["gravur_anbau"]
        z.update(zeit_3d_gesamt=d3["zeit"] if d3 else None, mm_3d=d3["laenge"] if d3 else None,
                 bearbeitungen_3d=d3["anzahl"] if d3 else None)
        z.update(mm_gross=gross_rest(p), mm_mittel=_n(p.get("mittel_mm")), mm_klein=_n(p.get("klein_mm")),
                 mm_gravur=_n(p.get("gravur")) + gravur_artikel(p, kopf), mm_gravur_anbau=gravur_anbau(p), einstiche_teil=_n(p.get("einstiche")) + _n(v.get("einstiche_abfall")),
                 einstiche_abfall=_n(v.get("einstiche_abfall")))
        pz = 0.0        # Gewinde nur mit € je Stück, keine Zeit im Preis (Patrick 22.10.2026)
        # Gewindezeit nur für die Zeiten (Plan Gewinde mit Zeiten, F3a, 16.12.2026): nie im Preis (pz bleibt 0)
        gew_s = _gewinde_modul().zeit_teil(p, k, tab_gew, c) if p.get("gewinde") else 0.0
        gp = gewinde_preis(p.get("gewinde"), tabellen["gewinde"], gewinde_preise_position(p, kopf))
        # Schneidgas je Stunde Laserzeit nach dem Gas der Schneiddaten (Plan B1)
        gz, gas_m3, gas_m3h = gas_kosten(sd, zb_je.get(mid(p), zb)["maschine"], einstellungen, v["gas_s"], oz)
        qz = _n(oz) / 3600 * s_laser + pz / 3600 * s_gew + gp + gz
        ze = sum(e["teil"] for e in zus[i] if not e["fremd"] and not e.get("vk"))
        zfr = sum(e["teil"] for e in zus[i] if e["fremd"] and not e.get("vk"))
        zv, zv_kosten = zusatz_vk_teil(zus[i])      # Preis = Verkaufspreis (23.11.2026), ohne: 0, bitgleich
        n_abm = teile_abm.get(abm_schluessel(p), 0)
        r_abm = ruest_abm + sonder_abm.get(abm_schluessel(p), 0) + form_abm + wand_abm.get(abm_schluessel(p), 0.0)
        if sw_gr is None:       # bis 25.10.2026 (bitgleich wie bisher)
            rm_i, sw_i = rm_teil[i], (wechsel_s / 3600 * s_sw / f8 if f8 else 0)
            rz = (f7 / f8 if f8 else 0) + (r_abm / n_abm if n_abm and c else 0)
        else:                   # Stangenwechsel der Gruppe nach Längenanteil wie das Material
            rm_i, sw_i = rm_teil[i], (sw_gr.get(gr, 0.0) * e / c if c else 0)
            rz = rm_i + sw_i + (r_abm / n_abm if n_abm and c else 0)
        az = sum(e["teil"](p, c) for e in weitere) if c else 0      # weitere Arbeitsschritte je Teil
        qk = qualitaet.kosten(p, c, tabellen) if c else None       # Plan X4: Qualitätskosten aus dem Prüfplan
        ql = qk["eur"] / c if qk else 0.0
        fr = fracht_je[i] if c else 0
        uz = (pausch_abm / n_abm if n_abm and c else 0) + (aufschlag / f8 if f8 and c else 0) + fr \
            + (prog_pos[i] / c if c else 0)
        zk = [zk_je[(i, n)] for n in range(len(zukauf.eintraege(p)))]
        zk_einst = float(sum(x["einstand"] for x in zk)) / c if c else 0
        zk_auf = float(sum(x["aufschlag"] for x in zk)) / c if c else 0
        # Ausschuss (Plan B2): verworfene Teile kosten Material und Laserzeit noch einmal anteilig
        # CALC-018: Ausschuss nach Regel (Werkstoff/Wand) erhöht den Satz dieser Position
        aus_plus = kalk_mehr.ausschuss_plus(p, k, aus_regeln) if aus_regeln else 0.0
        aus_fi = ausschuss_faktor(dict(einstellungen, ausschuss=ausschuss + aus_plus / 100)) if aus_plus else aus_f
        fa, qa = f * aus_fi, qz * aus_fi
        s_ = (f - sch + fa + fl) * (1 + zm) + (qz + qa + rz + az + ze + hz + ql) * (1 + zf) + zfr * (1 + zfl)
        # Selbstkosten: Herstellkosten + Programmierung, Pauschale, Angebotsaufschlag und Zukaufteile (ohne Fracht)
        wz = (pausch_abm / n_abm if n_abm and c else 0) + (aufschlag / f8 if f8 and c else 0) \
            + (prog_pos[i] / c if c else 0)
        sk_ = s_ + wz + zk_einst + zk_auf
        mat_g = (f - sch + fa + fl) * (1 + zm)      # Material mit Zuschlag: Basis des Gewinns auf Material (8)
        if selbst_basis:
            # Zukaufteile ohne Gewinn, nur mit ihrem Aufschlag (Patrick 26.10.2026, 8)
            gw, ohne = gewinn_fracht(sk_, sk_ - zk_einst - zk_auf if neu else sk_, fr, gew)
            if gm is not None:      # eigener Gewinnsatz auf das Material (Prüfung Kalkulationsbasis 8)
                gw, ohne = gw + mat_g * (gm - gew), ohne + mat_g * (gm - gew)
        else:           # festgeschrieben vor dem 23.10.2026: Gewinn nur auf die Herstellkosten (bitgleich wie bisher)
            gw = s_ * gew
            ohne = s_ * (1 + gew) + uz + zk_einst + zk_auf
        t_ = ohne / (1 - skonto)
        if zv:          # fester Verkaufspreis: nach Gewinn und Skonto, Differenz zu den Kosten ist Gewinn
            t_, ohne, gw, sk_ = t_ + zv, ohne + zv, gw + zv - zv_kosten, sk_ + zv_kosten
        nicht = rohrstuecke(p) - ein[0] if (stangen and not _leer(p.get("stueck"))) else None
        pr = pruefungen(p, w, positionen, tabellen.get("zusatzarbeiten") or (), tabellen["gewinde"])
        if _n(nicht) > 0:
            hinweis = "nicht vollständig eingeplant"
        elif d == 0 and not (beigestellt(p) and ein[0]):
            hinweis = "kein Schnittplan oder Preis"
        elif h is None and not manuell:
            hinweis = "keine Schneiddaten"
        elif "kontur" in pr:
            hinweis = pr["kontur"]
        elif not manuell and dreid.pruefen(p, maschine(kopf_von(p, kopf), k), profil=k.profile.get(p.get("profil_id"))):
            hinweis = dreid.pruefen(p, maschine(kopf_von(p, kopf), k),
                                    profil=k.profile.get(p.get("profil_id"))).split(": ", 1)[1]
        elif not manuell and d3 and d3["fehlt"]:
            hinweis = d3["fehlt"]
        elif "zusatz" in pr:
            hinweis = "Zusatzarbeit unbekannt"
        elif "zusatz_zeit" in pr:
            hinweis = f"{pr['zusatz_zeit']} ohne Zeit"
        elif "gewinde" in pr:
            hinweis = f"Gewinde '{pr['gewinde']}' nicht erkannt"
        elif "gewinde_preis" in pr:
            hinweis = f"Gewinde {pr['gewinde_preis']} ohne Preis"
        elif "satz" in pr:
            hinweis = pr["satz"]
        elif "baugruppe" in pr:
            hinweis = pr["baugruppe"]
        elif "bohrungen" in pr:
            hinweis = pr["bohrungen"]
        elif "anbau" in pr:
            hinweis = pr["anbau"]
        elif any(x["fehler"] for x in zk):
            hinweis = "Zukaufteil: " + next(x["fehler"] for x in zk if x["fehler"])
        elif qk and qk["hinweis"]:
            hinweis = qk["hinweis"]
        else:
            hinweis = ""
        z.update(zeit_manuell="ja" if manuell else "", zeit_extra=zeit_extra, gewinde_preis=gp,
                 zusatz_eigen_teil=ze, zusatz_fremd_teil=zfr, zusatz_teil=ze + zfr, zusatz_position=(ze + zfr) * c, zusatzarbeiten=zus[i],
                 **(dict(zusatz_vk_teil=zv, zusatz_vk_kosten_teil=zv_kosten) if zv else {}),
                 zusatz_text="; ".join(f"{e['name']} {zahl(e['menge'])} {e['einheit']}" for e in zus[i]),
                 zusatz_arbeit_s=sum(e.get("arbeit_s", 0.0) for e in zus[i]),
                 zusatz_arbeit_teil=sum(e["teil"] for e in zus[i] if e.get("arbeit_s")),
                 **{f"zusatz_{n}_teil": w for n, w in zusatz_aufteilung(zus[i]).items()})
        z.update(zeit_pruefung=pruef, pruefung_teil=pruef / 3600 * s_laser,
                 gravur_anbau_teil=0.0 if manuell else _n(anteile.get("gravur_anbau")) / 3600 * s_laser)
        z.update(laser_schneiden_teil=_n(oz) / 3600 * s_laser, gewinde_teil=pz / 3600 * s_gew + gp,
                 gewinde_zeit_teil=pz / 3600 * s_gew, arbeit_teil=az,
                 zuschlag_material_teil=(f - sch + fa + fl) * zm, lagerzins_teil=fl, zuschlag_fertigung_teil=(qz + qa + rz + az + ze + hz + ql) * zf,
                 schneidgas_teil=gz, gas_m3_teil=gas_m3, gas_m3h=gas_m3h,
                 zeit_gas=v["gas_s"] if gas_m3h else None, schrott_teil=-sch, ausschuss_mat_teil=fa, ausschuss_fert_teil=qa,
                 ausschuss_teil=fa + qa, ausschuss_plus=aus_plus,
                 handling_teil=hz, kundenmaterial="ja" if beigestellt(p) else "",
                 zuschlag_fremdleistung_teil=zfr * zfl, gewinn_teil=gw, skonto_teil=t_ - ohne,
                 selbst_teil=sk_, selbst_position=sk_ * c, gewinn_mat_teil=mat_g)
        # Anteile je Teil (nur Aufteilung von rz und uz, für die Staffelpreise je Satz bzw. Position)
        z.update(ruesten_maschine_teil=rm_i, stangenwechsel_teil=sw_i,
                 ruesten_abm_teil=(r_abm / n_abm if n_abm and c else 0),
                 pauschale_abm_teil=(pausch_abm / n_abm if n_abm and c else 0),
                 angebotsaufschlag_teil=(aufschlag / f8 if f8 and c else 0), programmierung_anteil=(prog_pos[i] / c if c else 0),
                 prog_min=prog_zeit[i][0], prog_hand=prog_zeit[i][1])
        # Zeitbild in 7 Zeitarten (Plan X2): Rüsten je Teil als Zeit [s] aus den € je Teil (€ / Satz × 3600; Rüsten
        # in € statt Minuten ergibt seine Zeit ebenso aus dem Satz), Dynamik als eigene Zeitart „Bewegung“
        z.update(zeit_ruest_maschine=rm_i / s_rm * 3600 if s_rm else 0.0,
                 zeit_stangenwechsel=sw_i / s_sw * 3600 if s_sw else 0.0,
                 zeit_ruest_abm=(r_abm / n_abm / s_ra * 3600 if n_abm and c and s_ra else 0.0),
                 zeit_dynamik="ja" if v.get("dyn") else "")
        z.update(qualitaet_teil=ql, qualitaet_min_teil=qk["min"] / c if qk and c else 0.0,
                 qualitaet_merkmale=qk["merkmale"] if qk else None, qualitaet_gepruefte=qk["gepruefte"] if qk else None,
                 qualitaet_stufe=qk["stufe"] if qk else "", qualitaet_hinweis=qk["hinweis"] if qk else "")
        z.update(laser_brutto=mz, einsparung=nz, laser_netto=oz, faktor_laserzeit=v.get("f_laser", 1.0), gewindezeit=gew_s, laser_teil=qz, ruesten_teil=rz,
                 zukauf_einstand_teil=zk_einst, zukauf_aufschlag_teil=zk_auf, zukauf_teil=zk_einst + zk_auf,
                 zukauf_fehlt=sum(1 for x in zk if x["fehler"]),
                 zukauf_einzeln=[dict(vk=float(x["vk"]), fehler=x["fehler"]) for x in zk],   # Unterzeilen je Anbauteil
                 herstell_teil=s_, pauschalen_teil=uz, fracht_teil=fr, preis_teil=t_, preis_position=t_ * c, herstell_position=s_ * c,
                 material_position=f * c, laser_position=qz * c, hinweis=hinweis, eingeplant=ein[0],
                 nicht_eingeplant=nicht)
        z.update(zeitbild.felder(z, maschine(kopf, k), einstellungen))
        zeilen[i] = z
    if fracht_eigen:                 # Anteil der eigenen Frachtzeile je Teil (nur Anzeige, nicht im Stückpreis)
        for i, z in enumerate(zeilen):
            if z:
                z["fracht_eigen_teil"] = fracht_eigen[i] or 0.0
    n_abm = len(teile_abm)
    # Musterteile (Patrick 28.10.2026): Preis 0, Kosten mit Gewinn auf die Serie bzw. als Musterkosten einmalig
    mu = _muster_umlegen(zeilen, positionen, kopf, skonto, ab)
    # Mindestpreis netto je Angebot (nach Skonto, vor MwSt): liegt die Summe darunter, steigen alle Stückpreise
    # im gleichen Verhältnis, bis der Mindestpreis erreicht ist (einmal je Angebot, keine zusätzliche Position)
    mindest = _n(einstellungen.get("mindestpreis"))
    kalkuliert = sum(z["preis_position"] for z in zeilen if z) + mu["einmalig"]
    if neu:     # ab 26.10.2026 (5a): Mindestpreis gilt für die Ware ohne Fracht, nach Abzug des Skontos
        ware = {id(z): z["preis_teil"] * (1 - skonto) - z["fracht_teil"] for z in zeilen if z}
        ware_ges = sum(ware[id(z)] * z["stueck"] for z in zeilen if z) + (mu["ware"] if mu["einmalig"] else 0.0)
        faktor = mindest / ware_ges if mindest > 0 and 0 < ware_ges < mindest else 1.0
        for z in zeilen:
            if z:
                plus = ware[id(z)] * (faktor - 1) / (1 - skonto)
                z.update(preis_teil=z["preis_teil"] + plus, preis_position=(z["preis_teil"] + plus) * z["stueck"],
                         mindestpreis_teil=plus)
        if mu["einmalig"]:
            mu["einmalig"] += mu["ware"] * (faktor - 1) / (1 - skonto)
    else:       # bis 25.10.2026: Verkaufspreis inkl. Fracht und Skonto
        faktor = mindest / kalkuliert if mindest > 0 and 0 < kalkuliert < mindest else 1.0
        for z in zeilen:
            if z:
                alt = z["preis_teil"]
                z.update(preis_teil=alt * faktor, preis_position=alt * faktor * z["stueck"],
                         mindestpreis_teil=alt * (faktor - 1))
        mu["einmalig"] *= faktor
    for i in mu["positionen"]:      # Musterkosten einmalig je Musterposition (Angebot: eine Zeile, Summe)
        zeilen[i]["muster_einmal_position"] = (zeilen[i]["muster_preis_position"] * mu["einmalig"] / mu["betrag"]
                                               if mu["einmalig"] and mu["betrag"] else 0.0)

    def _summe(n):
        return sum(z.get(n, 0.0) * z["stueck"] for z in zeilen if z)

    if mehrere:     # Sätze in den Summen: die der Maschine des Angebotskopfs
        s_laser, s_gew, s_rm, s_sw = satz_je[m_kopf]
    summen = dict(ruestzeit=ruest * laeufe, laeufe=laeufe, maschinen=masch,
                  teile_muster=sum(_n(positionen[i].get("stueck")) for i in stk_laser if i in muster_laser),
                  stangenwechsel=wechsel, stangenwechsel_sn=wechsel_sn, stangenwechsel_s=wechsel_s,
                  beladung_extra_s=beladung_extra_s,
                  stangen=len(stangen), beladungen=n_lad, beladungen_sn=n_sn, teile=f8,
                  abmessungen=n_abm, ruestzeit_abmessung=ruest_abm_min, ruesten_angebot_eur=ruest_eur,
                  ruesten_abmessung_eur=ruest_abm_eur,
                  ruesten=f7 + ruest_abm * n_abm + sum(sonder_abm.values()) + form_ges + sum(wand_abm.values()),
                  abmessungen_wand=wand_n, ruestzeit_wand=_n(wand_min) if wand_n else None,
                  ruestzeit_wand_weniger=wand_gespart_min, ruesten_wand=sum(wand_abm.values()),
                  abmessungen_sonder=len(sonder_abm), ruestzeit_sonder=ruest_sonder_min,
                  formen_weitere=n_formen, ruestzeit_form=ruest_form_min, ruesten_form=form_ges,
                  ausschuss_satz=100 * ausschuss,
                  ausschuss_regel_n=sum(1 for z in zeilen if z and z.get("ausschuss_plus")),     # CALC-018
                  pauschalen=pausch_abm * n_abm, zeugnisse=zeugnis_abm * n_abm, angebotsaufschlag=aufschlag, fracht=fracht,
                  fracht_modus=fracht_angebot.modus(kopf), fracht_umlage=fracht_umlage, fracht_hinweis=fracht_hinweis,
                  fracht_text=fracht_text, fracht_fehler=fracht_fehler,
                  positionen=sum(1 for i in laser if _n(positionen[i].get("stueck")) > 0),
                  programmierung=sum(prog_pos.values()),
                  programmierung_min=(None if any(m is None for m, _ in prog_zeit.values()) else
                                      sum(m for i, (m, _) in prog_zeit.items() if _n(positionen[i].get("stueck")) > 0)),
                  programmierung_hand=sum(1 for i, (_, h) in prog_zeit.items() if h and _n(positionen[i].get("stueck")) > 0),
                  programmierung_gleich=prog_gleich,
                  programmierung_grund=einstellungen.get("programmierung_zeit"),
                  programmierung_kontur=_n(einstellungen.get("programmierung_kontur")),
                  programmierung_position=_n(einstellungen.get("programmierung_teil")),
                  zukaufteile=sum(_n(positionen[i].get("stueck")) for i in zk_pos),
                  material=sum(z["material_position"] for z in zeilen if z),
                  laser=sum(z["laser_position"] for z in zeilen if z),
                  zusatz=sum(z["zusatz_position"] for z in zeilen if z),
                  handling_beistellung=sum(z.get("handling_teil", 0) * z["stueck"] for z in zeilen if z),
                  herstell=sum(z["herstell_position"] for z in zeilen if z),
                  selbst=sum(z["selbst_position"] for z in zeilen if z),
                  gewinn_basis=GEWINN_SELBST if selbst_basis else GEWINN_HERSTELL,
                  verkauf=sum(z["preis_position"] for z in zeilen if z) + mu["einmalig"])
    # Einzelne Kostenarten (Material + Laser + Gewinde + Rüsten + Stangenwechsel + Zusatzarbeiten + Zuschläge
    # = Herstellkosten; Herstellkosten + Programmierung + Pauschalen + Aufschlag + Zukaufteile = Selbstkosten;
    # Selbstkosten + Gewinn + Fracht + Skonto = Verkaufspreis)
    # Zeitbild in 7 Zeitarten über das Angebot [s] und was mangels Feld nicht gerechnet wurde (Plan X2)
    summen.update(zeitbild=zeitbild.summen(zeilen),
                  zeitbild_fehlt=zeitbild.nicht_beruecksichtigt(zeilen, maschine(kopf, k), einstellungen))
    summen.update(laser_schneiden=_summe("laser_schneiden_teil"), gewinde=_summe("gewinde_teil"),
                  schneidgas=_summe("schneidgas_teil"), schrott=_summe("schrott_teil"),
                  gas_m3=sum(_n(z.get("gas_m3_teil")) * z["stueck"] for z in zeilen if z),
                  gas_rechnung=any(z.get("gas_m3_teil") is not None for z in zeilen if z),
                  ausschuss=_summe("ausschuss_teil"), ausschuss_material=_summe("ausschuss_mat_teil"),
                  ausschuss_fertigung=_summe("ausschuss_fert_teil"),
                  gravur_anbau=_summe("gravur_anbau_teil"), pruefung_anbau=_summe("pruefung_teil"),
                  ruesten_maschine=ruest_maschine,
                  ruesten_abmessungen=ruest_abm * n_abm + sum(sonder_abm.values()) + form_ges + sum(wand_abm.values()),
                  stangenwechsel_kosten=wechsel_s / 3600 * s_sw,
                  zuschlag_material=_summe("zuschlag_material_teil"),
                  zuschlag_fertigung=_summe("zuschlag_fertigung_teil"),
                  zuschlag_fremdleistung=_summe("zuschlag_fremdleistung_teil"), gewinn=_summe("gewinn_teil"),
                  skonto=_summe("skonto_teil"), skonto_satz=100 * skonto, arbeitsschritte=_summe("arbeit_teil"),
                  zusatz_eigen=_summe("zusatz_eigen_teil"), zusatz_fremd=_summe("zusatz_fremd_teil"),
                  zusatz_ruesten=_summe("zusatz_ruesten_teil"), zusatz_personal=_summe("zusatz_personal_teil"),
                  zusatz_maschine=_summe("zusatz_maschine_teil"),
                  qualitaet=_summe("qualitaet_teil"), qualitaet_min=_summe("qualitaet_min_teil"),
                  zukauf_einstand=_summe("zukauf_einstand_teil"), zukauf_aufschlag=_summe("zukauf_aufschlag_teil"),
                  zukauf_fehlt=sum(z["zukauf_fehlt"] for z in zeilen if z), zukauf=zk_gruppen,
                  baugruppe_eigen=_summe("bg_eigen_teil"), baugruppe_fremd=_summe("bg_fremd_teil"),
                  baugruppe_schweiss_min=_summe("bg_schweiss_min"),
                  baugruppe_einmal=_summe("bg_einmal_teil"), baugruppe_zeit_min=_summe("bg_zeit_min"),
                  baugruppe_laufend_eigen=_summe("bg_laufend_eigen_teil"),
                  baugruppe_einmal_ruesten=_summe("bg_einmal_ruesten_teil"),
                  baugruppe_fremd_staffel=_summe("bg_fremd_staffel_teil"),
                  baugruppe_getrennt_eigen=_summe("bg_getrennt_eigen_teil"),
                  baugruppe_getrennt_fremd=_summe("bg_getrennt_fremd_teil"),
                  baugruppen=sum(1 for i in bg_pos if _n(positionen[i].get("stueck")) > 0))
    summen.update(muster_betrag=mu["betrag"], muster_einmalig=mu["einmalig"], muster_zeile=mu["zeile"],
                  muster_ohne_serie=mu["ohne_serie"], muster_positionen=len(mu["positionen"]),
                  muster_pos=[positionen[i].get("pos") for i in mu["positionen"]], muster_umgelegt=mu["umgelegt"],
                  # Abruf-Angebot: der Musterwert, der auf die übrigen Abrufe des Jahres entfällt (Kosten gehen auf)
                  muster_spaeter=-(mu["betrag"] - mu["umgelegt"]) if ab and mu["positionen"] and not mu["zeile"] else 0.0)
    # Abruf-/Rahmenangebot: Kennzahlen für Kostenübersicht, PDF und Staffeln
    summen.update(abruf=bool(ab), abruf_n=ab["n"] if ab else None, programmierung_voll=prog_voll,
                  lagerzins=_summe("lagerzins_teil"), lagerzins_satz=100 * ab["zins"] if ab else 0.0)
    summen.update(eilzuschlag_satz=100 * eil,
                  eilzuschlag=summen["zuschlag_fertigung"] * eil / zf if eil > 0 and zf > 0 else 0.0)
    summen.update(verkauf_kalkuliert=kalkuliert, mindestpreis=mindest, mindestpreis_gilt=faktor > 1,
                  mindestpreis_anhebung=summen["verkauf"] - kalkuliert)
    summen.update(satz_laser=s_laser, satz_maschine=satz_h, zeitbasis_gespeichert=zb["gespeichert"],
                  gewinn_material_satz=100 * gm if gm is not None and selbst_basis else None,
                  faktor_laserzeit=f_laser,
                  ausschuss_faktor=aus_f, wiederholt_prog=sum(1 for i in laser if positionen[i].get("id") in wdh
                                                               and _n(positionen[i].get("stueck")) > 0))
    if any(z and z.get("zusatz_vk_teil") for z in zeilen):      # Preis = Verkaufspreis (23.11.2026)
        summen.update(zusatz_vk=_summe("zusatz_vk_teil"), zusatz_vk_kosten=_summe("zusatz_vk_kosten_teil"))
    summen["zeiten"] = arbeitszeiten(zeilen, positionen, summen, zb, satz, weitere, n_lad)
    ph = personal_hinweise(zb, summen["zeiten"])     # Paket B: mögliche Doppelzählung Bediener (nur wenn es eine gibt)
    if ph:
        summen["personal_hinweise"] = ph
    return zeilen, summen


def gewinn_fracht(selbst, basis, fracht, gewinn):
    """Gemeinsame Preisschicht aller Kalkulationszeilen und der Staffeln (Plan „Kalkulation und Berechnung
    verbessern“ C2): Gewinn = Basis × Gewinn (Basis = Selbstkosten ohne die Zukaufteile, Preisregeln ab 26.10.2026),
    Betrag ohne Skonto = Selbstkosten + Gewinn + Fracht (Fracht ohne Gewinn). Ergebnis (Gewinn, Betrag ohne Skonto);
    das Skonto rechnet der Aufrufer im Hundert ein (÷ (1 − Skonto)). Gleiche Rechenreihenfolge wie bisher an allen
    vier Stellen, damit jeder Preis bitgleich bleibt."""
    gw = basis * gewinn
    return gw, selbst + gw + fracht


def blech_gewinde_preis(p, gewinde, kopf=None):
    """Gewinde eines Blechs (Zukaufteil aus dem Blech-Editor bzw. der STEP) in € je Teil: Gewinde geprüft × Preis je
    Stück (Einstellungen › Gewinde bzw. Bohrungen prüfen). Wir schneiden sie selbst (Patrick 03.11.2026), sie kommen
    zum Blech-EK als Fertigung dazu. Andere Zukaufteile 0."""
    from . import blech
    if _leer(p.get("gewinde")) or blech.lesen(p.get("technik")) is None:
        return 0.0
    return gewinde_preis(p.get("gewinde"), gewinde, gewinde_preise_position(p, kopf))


def _zukaufteil_zeile(p, c, zk, fr, skonto, satz_text=None, gew=0.0, zus=(), zuschlaege=(0.0, 0.0), zk_gewinn=True,
                      gewinde=0.0):
    """Kalkulationszeile einer Zukaufteil-Position: alle Fertigungswerte 0, Preis je Teil = (Einstand + Aufschlag der
    Zukaufteile + Zusatzarbeiten mit Zuschlag Fertigung bzw. Fremdleistung) × (1 + Gewinn) + Frachtanteil, mit Skonto
    (gew = 0: ohne Gewinn, festgeschrieben vor dem 23.10.2026). Zusatzarbeiten (zus, Einträge aus _zusatz_umlegen,
    z. B. Sägen von Vollmaterial) zählen seit 25.10.2026; ohne sie bleibt alles wie bisher. Fehlt der Einkaufspreis,
    rechnet sie ohne ihn und meldet es. zk_gewinn=False (Preisregeln ab 26.10.2026): Gewinn nur auf die
    Zusatzarbeiten, die Zukaufteile tragen nur ihren Aufschlag. gewinde = Gewinde eines Blechs in € je Teil
    (blech_gewinde_preis), eigene Fertigung mit Zuschlag Fertigung und Gewinn wie die Zusatzarbeiten."""
    zk_einst = float(sum(x["einstand"] for x in zk)) / c if c else 0
    zk_auf = float(sum(x["aufschlag"] for x in zk)) / c if c else 0
    zf, zfl = zuschlaege
    ze = sum(e["teil"] for e in zus if not e["fremd"] and not e.get("vk"))
    zfr = sum(e["teil"] for e in zus if e["fremd"] and not e.get("vk"))
    zv, zv_kosten = zusatz_vk_teil(zus)         # Preis = Verkaufspreis (23.11.2026), ohne: 0, bitgleich
    gp = float(gewinde or 0.0)
    herstell = (ze + gp) * (1 + zf) + zfr * (1 + zfl)
    sk_ = zk_einst + zk_auf + herstell
    if zk_gewinn:       # bis 25.10.2026 (bitgleich wie bisher)
        gw = sk_ * gew
        ohne = fr + sk_ if not gew else sk_ * (1 + gew) + fr
    else:
        gw, ohne = gewinn_fracht(sk_, herstell, fr, gew)
    t_ = ohne / (1 - skonto)
    if zv:
        t_, ohne, gw, sk_ = t_ + zv, ohne + zv, gw + zv - zv_kosten, sk_ + zv_kosten
    if not zk:
        hinweis = "Zukaufteil: kein Zukaufartikel"
    elif any(x["fehler"] for x in zk):
        hinweis = "Zukaufteil: " + next(x["fehler"] for x in zk if x["fehler"])
    else:
        hinweis = satz_text or ""
    null = dict.fromkeys(("handling_teil", "material_gruppe", "anteil", "material_teil", "zeit_extra", "gewinde_preis",
                          "zusatz_eigen_teil", "zusatz_fremd_teil", "zusatz_teil", "zusatz_position",
                          "zusatz_arbeit_s", "zusatz_arbeit_teil",
                          "laser_schneiden_teil", "gewinde_teil", "gewinde_zeit_teil", "arbeit_teil",
                          "zuschlag_material_teil", "zuschlag_fertigung_teil", "zuschlag_fremdleistung_teil",
                          "einsparung", "gewindezeit", "laser_teil", "ruesten_teil", "herstell_teil",
                          "herstell_position", "material_position", "laser_position", "ruesten_maschine_teil",
                          "stangenwechsel_teil", "ruesten_abm_teil", "pauschale_abm_teil", "angebotsaufschlag_teil",
                          "programmierung_anteil", "zeit_pruefung", "pruefung_teil", "gravur_anbau_teil",
                          "schneidgas_teil", "schrott_teil", "ausschuss_mat_teil", "ausschuss_fert_teil",
                          "ausschuss_teil"), 0.0)
    null.update(prog_min=None, prog_hand=False)
    z = dict(null, pos=p.get("pos"), artikel=p.get("artikel"), stueck=c, wand_stufe=None, gas=None,
             vorschub_gross=None, vorschub_mittel=None, vorschub_klein=None, vorschub_gravur=None, einstechzeit=None,
             **{f"zeit_{n}": None for n in ZEITANTEILE}, zeit_3d_gesamt=None, mm_3d=None, bearbeitungen_3d=None, mm_gross=None, mm_mittel=None, mm_klein=None,
             mm_gravur=None, mm_gravur_anbau=None, einstiche_teil=None, zeit_manuell="", zusatzarbeiten=[], zusatz_text="", skonto_teil=t_ - ohne, laser_brutto=None,
             laser_netto=None, zukauf_einstand_teil=zk_einst, zukauf_aufschlag_teil=zk_auf,
             zukauf_teil=zk_einst + zk_auf, zukauf_fehlt=sum(1 for x in zk if x["fehler"]) + (0 if zk else 1),
             pauschalen_teil=fr, fracht_teil=fr, preis_teil=t_, preis_position=t_ * c, hinweis=hinweis,
             gewinn_teil=gw, selbst_teil=sk_, selbst_position=sk_ * c,
             eingeplant=None, nicht_eingeplant=None, zukaufteil=True, kundenmaterial="")
    if zus:
        z.update(zusatz_eigen_teil=ze, zusatz_fremd_teil=zfr, zusatz_teil=ze + zfr, zusatz_position=(ze + zfr) * c,
                 **(dict(zusatz_vk_teil=zv, zusatz_vk_kosten_teil=zv_kosten) if zv else {}), zusatzarbeiten=list(zus),
                 zusatz_text="; ".join(f"{e['name']} {zahl(e['menge'])} {e['einheit']}" for e in zus),
                 zusatz_arbeit_s=sum(e.get("arbeit_s", 0.0) for e in zus),
                 zusatz_arbeit_teil=sum(e["teil"] for e in zus if e.get("arbeit_s")),
                 **{f"zusatz_{n}_teil": w for n, w in zusatz_aufteilung(zus).items()},
                 zuschlag_fertigung_teil=ze * zf, zuschlag_fremdleistung_teil=zfr * zfl,
                 herstell_teil=herstell, herstell_position=herstell * c)
    if gp:
        z.update(gewinde_preis=gp, gewinde_teil=gp, zuschlag_fertigung_teil=(ze + gp) * zf, herstell_teil=herstell,
                 herstell_position=herstell * c)
    return z


def _baugruppe_zeile(p, c, zk, fr, skonto, zuschlaege, tabellen, saetze, selbst_basis=True, zk_gewinn=True, mengen=None):
    """Kalkulationszeile einer Schweißbaugruppe: eigene Leistungen (Nahtgruppen, Arbeitsgänge, umgelegte Einmalkosten;
    baugruppe.rechnen) als Fertigung mit Zuschlag Fertigung bzw. als Fremdleistung mit Zuschlag Fremdleistung, dazu
    Gewinn, Zukaufteile der Baugruppe (z. B. Schrauben je Satz), Frachtanteil und Skonto wie jede Position. Kein
    Material, keine Laserzeit (die Einzelteile sind eigene Positionen). selbst_basis: Gewinn auch auf die Zukaufteile
    (Selbstkosten), sonst nur auf die eigenen Leistungen (festgeschrieben vor dem 23.10.2026)."""
    zf, zfl, gew = zuschlaege
    r = baugruppe.rechnen(p, tabellen, saetze, c, mengen)
    eigen, fremd = r["eigen"], r["fremd"]
    zk_einst = float(sum(x["einstand"] for x in zk)) / c if c else 0
    zk_auf = float(sum(x["aufschlag"] for x in zk)) / c if c else 0
    s_ = eigen * (1 + zf) + fremd * (1 + zfl)
    sk_ = s_ + zk_einst + zk_auf
    # Schnellkalkulation (12.11.2026): Material und Zukauf pauschal je Baugruppe; ohne Eintrag bitgleich
    sm, szk = _n(r.get("schnell_material")), _n(r.get("schnell_zukauf"))
    if sm or szk:
        sk_ += sm + szk
        zk_einst += szk
    if selbst_basis and (sm or szk):
        gw, ohne = gewinn_fracht(sk_, sk_ if zk_gewinn else s_ + sm, fr, gew)
    elif selbst_basis:
        gw, ohne = gewinn_fracht(sk_, sk_ if zk_gewinn else s_, fr, gew)      # ab 26.10.2026: Zukaufteile ohne Gewinn
    else:
        gw = s_ * gew
        ohne = s_ * (1 + gew) + fr + zk_einst + zk_auf
        if sm:
            gw, ohne = gw + sm * gew, ohne + sm * (1 + gew)
    t_ = ohne / (1 - skonto)
    if r["fehler"]:
        hinweis = r["fehler"]
    elif r["warnungen"]:
        hinweis = r["warnungen"][0]
    elif any(x["fehler"] for x in zk):
        hinweis = "Zukaufteil: " + next(x["fehler"] for x in zk if x["fehler"])
    else:
        hinweis = ""
    # Einmalkosten (Rüstzeit, Vorrichtung …) je Baugruppe: in den Staffeln wie Rüsten (umlegen oder separat); mit
    # 'Einmalkosten als eigene Zeile' (Stammdaten der Baugruppe) im Angebot und in den Staffeln eine eigene Zeile
    e_f = r["einmal_fremd"]
    e_e = r["einmal"] - e_f
    getrennt = bool(((baugruppe.lesen(p.get("baugruppe")) or {}).get("stamm") or {}).get("einmal_getrennt"))
    z = _zukaufteil_zeile(p, c, zk, fr, skonto)
    z.update(zukaufteil=False, baugruppe=True, zusatz_eigen_teil=0.0, zusatz_fremd_teil=0.0,
             bg_eigen_teil=eigen, bg_fremd_teil=fremd, bg_einmal_teil=r["einmal"],
             bg_laufend_eigen_teil=eigen - e_e, bg_einmal_ruesten_teil=0.0 if getrennt else e_e,
             bg_fremd_staffel_teil=fremd - (e_f if getrennt else 0.0),
             bg_getrennt_eigen_teil=e_e if getrennt else 0.0, bg_getrennt_fremd_teil=e_f if getrennt else 0.0,
             bg_einmal_preis_teil=(e_e * (1 + zf) + e_f * (1 + zfl)) * (1 + gew) / (1 - skonto) if getrennt else 0.0,
             bg_zeit_min=r["zeit_min"],
             bg_schweiss_min=r["schweiss_min"], bg_naht_m=r["naht_m"], bg_zeilen=r["zeilen"],
             bg_zeiten=r.get("zeiten"),
             **({"material_teil": sm, "material_position": sm * c, "zukauf_einstand_teil": zk_einst,
                 "zukauf_teil": zk_einst + zk_auf} if sm or szk else {}),
             zuschlag_fertigung_teil=eigen * zf, zuschlag_fremdleistung_teil=fremd * zfl, gewinn_teil=gw,
             selbst_teil=sk_, selbst_position=sk_ * c,
             herstell_teil=s_, herstell_position=s_ * c, skonto_teil=t_ - ohne, preis_teil=t_, preis_position=t_ * c,
             zukauf_fehlt=sum(1 for x in zk if x["fehler"]), hinweis=hinweis)
    return z


def weitere_schritte(zb, teile, n_stangen, teile_abm, n_positionen):
    """Arbeitsschritte mit Zeitvorgabe (nicht SCHRITTE_FEST) und Zeit > 0: je Schritt Mengen, Zeiten, Kosten und
    die Umlage je Teil teil(p, Stückzahl). Rüstzeit je Angebot und Zeit je Stange werden gleichmäßig auf alle
    Teile verteilt, Rüstzeit je Abmessung auf die Teile dieser Abmessung, Zeit je Position auf deren Teile."""
    out = []
    for z in zb["schritte"]:
        name = z.get("schritt")
        ruest_min, zeit_s = _n(z.get("ruestzeit")), _n(z.get("zeit"))
        if name in SCHRITTE_FEST:
            continue
        sid, satz = _schritt_satz(zb, z)
        n_pers, n_helf, sid_h, satz_h = schritt_besetzung(zb, z, sid, satz)
        satz_1 = satz                       # Stundensatz einer Person (Anzeige)
        if (n_pers, n_helf) != (1, 0):      # Paket B: mehrere Personen bzw. Helfer; sonst rechnet alles wie bisher
            satz = n_pers * satz + n_helf * satz_h
        bezug = z.get("bezug") or "Teil"
        menge = {"Teil": teile, "Stange": n_stangen, "Position": n_positionen}.get(bezug, teile)
        rb = z.get("ruest_bezug") or "Angebot"
        n_ruest = (len(teile_abm) if rb == "Abmessung" else 1) if teile else 0

        def teil(p, c, ruest_min=ruest_min, zeit_s=zeit_s, satz=satz, bezug=bezug, menge=menge, rb=rb):
            """Kosten dieses Schritts je Teil einer Position mit c Stück."""
            n_abm = teile_abm.get(abm_schluessel(p), 0)
            if not (ruest_min or zeit_s) or not teile:
                return 0
            r = (ruest_min / 60 * satz / n_abm if n_abm else 0) if rb == "Abmessung" else ruest_min / 60 * satz / teile
            if bezug == "Position":
                return r + zeit_s / 3600 * satz / c
            if bezug == "Stange":
                return r + zeit_s * menge / 3600 * satz / teile
            return r + zeit_s / 3600 * satz
        out.append(dict(schritt=name, satz_id=sid, satz=satz, art=z.get("art") or "Personal",
                        parallel=z.get("parallel") == "ja", ruest_min=ruest_min * n_ruest, ruest_einzeln=ruest_min,
                        ruest_bezug=rb, n_ruest=n_ruest, zeit_s=zeit_s, bezug=bezug, menge=menge, teil=teil))
        if (n_pers, n_helf) != (1, 0):
            out[-1].update(personen=n_pers, helfer=n_helf, satz_person=satz_1, satz_helfer_id=sid_h,
                           satz_helfer=satz_h)
    return out


def _ob(w):
    o = str(w or "").strip()
    return "" if o.lower() == ROH else o


def material_verpackung(profil_id, werkstoff_id, oberflaeche, tabellen):
    """Paket D: Verpackung / Schutz eines Materials aus dem Materialstamm (tabellen['material_verpackung'], Zeile mit derselben Oberfläche, sonst die
    ohne Oberfläche); None = unbekannt."""
    zeilen = [z for z in (tabellen.get("material_verpackung") or ())
              if z.get("profil_id") == profil_id and z.get("werkstoff_id") == werkstoff_id and z.get("verpackung")]
    for z in sorted(zeilen, key=lambda z: _ob(z.get("oberflaeche")) != _ob(oberflaeche)):
        if _ob(z.get("oberflaeche")) in (_ob(oberflaeche), ""):
            return z["verpackung"]
    return None


def vorbereitung_regel(regeln, kat, oberflaeche, verpackung):
    """Paket D: genaueste aktive Regel für Kategorie, Oberfläche und Verpackung (gefüllte Kategorie/Oberfläche vor
    leer), sonst None. Ohne Verpackung (unbekannt) nie eine Regel."""
    if not verpackung:
        return None
    passend = [r for r in regeln if r.get("aktiv") != "nein" and r.get("verpackung") == verpackung
               and (not r.get("kategorie") or r["kategorie"] == kat)
               and (not _ob(r.get("oberflaeche")) or _ob(r["oberflaeche"]) == _ob(oberflaeche))]
    return max(passend, key=lambda r: (bool(r.get("kategorie")) + bool(_ob(r.get("oberflaeche"))),), default=None)


def verpackungseinheit(profil_id, werkstoff_id, tabellen):
    """Stangen je Verpackungseinheit (Bund) aus den Material-Lieferanten (tabellen['material_ve'], bevorzugter
    zuerst), sonst None."""
    zeilen = [z for z in (tabellen.get("material_ve") or ())
              if z.get("profil_id") == profil_id and z.get("werkstoff_id") == werkstoff_id
              and _n(z.get("ve_stangen")) > 0]
    zeilen.sort(key=lambda z: z.get("bevorzugt") != "ja")
    return int(_n(zeilen[0]["ve_stangen"])) if zeilen else None


def materialvorbereitung(zb, kopf, positionen, stangen, k, tabellen):
    """Paket D (Patrick 11.12.2026): Auspacken und Bereitstellen der Lieferstangen je Material (Profil, Werkstoff,
    Oberfläche; ohne Kundenmaterial) als weitere Arbeitsschritte wie weitere_schritte: Zeit = Je Verpackungseinheit ×
    Bunde + Je Stange × Stangen + Je Meter × Meter, Kosten × Personen × Satz, je Teil nach Länge verteilt. Nie je
    Teil; ohne Verpackungsangabe oder ohne passende Regel nichts."""
    regeln = zb.get("vorbereitung") or ()
    if not regeln or not stangen:
        return []
    je = {}
    for s in stangen:
        g = gruppe_der_stange(s)
        if "Kunde" in g[4:]:
            continue
        x = je.setdefault((g[0], g[1], _ob(g[2])), dict(n=0, mm=0.0))
        x["n"] += 1
        x["mm"] += _n(s.get("stange"))
    out = []
    for (pid, wid, ob), x in sorted(je.items(), key=lambda kv: tuple(str(v) for v in kv[0])):
        r = vorbereitung_regel(regeln, kategorie(wid, k), ob, material_verpackung(pid, wid, ob, tabellen))
        if r is None:
            continue
        ve = verpackungseinheit(pid, wid, tabellen)
        n_ve = math.ceil(x["n"] / ve) if ve else 1
        ruest_min = _n(r.get("ruestzeit"))
        zeit_s = _n(r.get("zeit_stange")) + _n(r.get("zeit_m")) * x["mm"] / 1000 / x["n"]
        sid, satz_1 = _schritt_satz(zb, {"satz": r.get("satz")})
        n_pers = max(_personen(r.get("personen"), 1), 1)
        satz = satz_1 * n_pers
        teile = [p for p in positionen if not beigestellt(p) and _n(p.get("stueck")) > 0
                 and (p.get("profil_id"), p.get("werkstoff_id"), oberflaeche_von(p)) == (pid, wid, ob)]
        laenge = sum(_n(p.get("laenge")) * _n(p.get("stueck")) for p in teile)
        kosten = (ruest_min * n_ve + zeit_s * x["n"] / 60) / 60 * satz
        ids = {id(p) for p in teile}

        def teil(p, c, kosten=kosten, laenge=laenge, ids=ids):
            return kosten * _n(p.get("laenge")) / laenge if id(p) in ids and laenge else 0.0
        name = f"{r['regel']} ({pid}, {wid}{', ' + ob if ob else ''})"
        out.append(dict(schritt=name, satz_id=sid, satz=satz, art="Personal", parallel=True,
                        ruest_min=ruest_min * n_ve, ruest_einzeln=ruest_min, ruest_bezug="Verpackungseinheit",
                        n_ruest=n_ve, zeit_s=zeit_s, bezug="Stange", menge=x["n"], teil=teil, vorbereitung=True,
                        regel=r["regel"],
                        quelle="Materialvorbereitung" + (" (Schätzwert)" if r.get("schaetzwert") == "ja" else "")
                        + f", {r.get('verpackung')}" + (f", {ve} Stangen je Bund" if ve else ", ein Bund"),
                        **({"personen": n_pers, "helfer": 0, "satz_person": satz_1, "satz_helfer_id": sid,
                            "satz_helfer": satz_1} if n_pers != 1 else {})))
    return out


def _personen(w, vorgabe):
    return int(w) if isinstance(w, (int, float)) and not isinstance(w, bool) and w >= 0 else vorgabe


def schritt_besetzung(zb, z, sid, satz):
    """Paket B (Personal, 11.12.2026): (Personen, Helfer, Stundensatz-ID Helfer, €/h Helfer) eines Arbeitsschritts.
    Personen leer = 1 (mit dem Satz des Schritts), Helfer leer = 0; Stundensatz Helfer leer = Satz des Schritts.
    Ältere Snapshots haben die Felder nicht und rechnen wie bisher mit einer Person."""
    z = z or {}
    n_pers = max(_personen(z.get("personen"), 1), 1)
    n_helf = _personen(z.get("helfer"), 0)
    sid_h = z.get("satz_helfer") or None
    if not sid_h:
        return n_pers, n_helf, sid, satz
    if sid_h == SATZ_MASCHINE:
        return n_pers, n_helf, sid_h, _n(zb["maschine"].get("stundensatz"))
    return n_pers, n_helf, sid_h, _n(zb["saetze"].get(sid_h))


def arbeitszeiten(zeilen, positionen, summen, zb, satz, weitere, n_stangen):
    """Zeiten und Kosten je Arbeitsschritt aus derselben Rechnung wie die Kalkulation (nichts wird doppelt
    gerechnet): [{schritt, art, parallel, menge, einheit, ruest_min, zeit_einheit_s, gesamt_min, satz_id, satz,
    kosten, formel, quelle, fest}]. gesamt_min None = Betrag ohne Zeit (Festpreis, Pauschale)."""
    teile = summen["teile"]
    zl = [z for z in zeilen if z]
    art = {z.get("schritt"): z for z in zb["schritte"]}

    def zeile(name, menge, einheit, ruest_min, zeit_s, gesamt_min, kosten, formel, quelle, art_=None, sid=None,
              satz_=None, parallel=None, fest=True):
        a = art.get(name) or {}
        return dict(schritt=name, art=art_ or a.get("art") or "Maschine",
                    parallel=parallel if parallel is not None else a.get("parallel") == "ja", menge=menge,
                    einheit=einheit, ruest_min=ruest_min, zeit_einheit_s=zeit_s, gesamt_min=gesamt_min, satz_id=sid,
                    satz=satz_, kosten=kosten, formel=formel, quelle=quelle, fest=fest)
    laser_s = sum(_n(z["laser_netto"]) * z["stueck"] for z in zl)
    manuell = sum(1 for z in zl if z["zeit_manuell"] == "ja")
    step = sum(1 for p in positionen if not _leer(p.get("a_schnitt")) or not _leer(p.get("innen")))
    quelle = "Schneiddaten × Schneidweg" + (f" (STEP bei {step} Pos.)" if step else "")         + (f"; von Hand bei {manuell} Pos." if manuell else "")
    sid, sl = satz["Laser schneiden"]
    out = [zeile("Laser schneiden", teile, "Teile", None, laser_s / teile if teile else None, laser_s / 60,
                 summen["laser_schneiden"], f"{zahl(laser_s / 60, 2)} min / 60 × {zahl(sl, 2)} €/h", quelle,
                 sid=sid, satz_=sl)]
    if summen.get("schneidgas"):        # Plan B1: Gaskosten je Stunde Laserzeit, ohne eigene Zeit
        if summen.get("gas_rechnung"):      # aus Düse und Gasdruck (Patrick 29.10.2026)
            text = (f"{zahl(summen.get('gas_m3', 0), 2)} m³ aus Düse und Gasdruck × Gaspreis €/m³"
                    + (" (übrige Positionen Zuschlag €/h)" if any(z.get("gas_m3_teil") is None and z.get("schneidgas_teil")
                                                                 for z in zl) else ""))
            herkunft = "Schneiddaten + Einstellungen"
        else:
            text = f"{zahl(laser_s / 60, 2)} min / 60 × Zuschlag Schneidgas der Maschine (N₂ bzw. O₂ €/h)"
            herkunft = "Maschine (Snapshot)" if zb["gespeichert"] else "Maschine (Stammdaten)"
        out.append(zeile("Schneidgas", teile, "Teile", None, None, None, summen["schneidgas"], text, herkunft))
    gew_s = sum(_n(z["gewindezeit"]) * z["stueck"] for z in zl)
    gew_zeit = sum(z["gewinde_zeit_teil"] * z["stueck"] for z in zl)
    sid, sg = satz["Gewinde"]
    if gew_s and not gew_zeit:      # Gewindezeit nur für die Zeiten (16.12.2026), Preis je Gewinde als Festpreis
        formel, herkunft = (f"{zahl(gew_s / 60, 2)} min (nur Zeit; Preis je Gewinde siehe Gewinde Festpreis)",
                            "Gewindeliste: Grundzeit + Länge × 2 ÷ (Steigung × Drehzahl) × Werkstofffaktor")
    else:
        formel, herkunft = (f"{zahl(gew_s / 60, 2)} min / 60 × {zahl(sg, 2)} €/h",
                            "Stammdaten Gewinde (Zeit je Gewinde)")
    out.append(zeile("Gewinde", teile, "Teile", None, gew_s / teile if teile else None, gew_s / 60, gew_zeit,
                     formel, herkunft, sid=sid, satz_=sg))
    gew_fest = summen["gewinde"] - gew_zeit
    out.append(zeile("Gewinde Festpreis", teile, "Teile", None, None, None, gew_fest, "Anzahl × Preis je Gewinde",
                     "Stammdaten Gewinde (Festpreis)", art_="Fremd/Preis"))
    sid, sr = satz["Rüsten Maschine"]
    rm = summen["ruestzeit"]
    fest = summen.get("ruesten_angebot_eur")
    out.append(zeile("Rüsten Maschine", 1, "Angebot", rm, None, rm, summen["ruesten_maschine"],
                     (f"fester Betrag {zahl(fest, 2)} € je Angebot (≙ {zahl(rm, 1)} min bei {zahl(sr, 2)} €/h)"
                      if fest is not None else
                      f"{zahl(rm, 1)} min / 60 × {zahl(sr, 2)} €/h")
                     + (f", {summen['laeufe']} Läufe (Muster getrennt von der Serie)"
                        if summen.get("laeufe", 1) > 1 else ""),
                     "Maschine (Snapshot)" if zb["gespeichert"] else "Maschine (Stammdaten)", sid=sid, satz_=sr))
    sid, sa = satz["Rüsten je Abmessung"]
    ra = summen["abmessungen"] * summen["ruestzeit_abmessung"] - summen.get("ruestzeit_wand_weniger", 0.0)
    wand_txt = (f", davon {summen['abmessungen_wand']} nur Wand anders mit je {zahl(summen['ruestzeit_wand'], 1)} min"
                if summen.get("abmessungen_wand") else "")
    out.append(zeile("Rüsten je Abmessung", summen["abmessungen"], "Abmessungen", ra, None, ra,
                     summen["ruesten_abmessungen"],
                     f"{summen['abmessungen']} × {zahl(summen['ruesten_abmessung_eur'], 2)} € (fester Betrag, ≙ "
                     f"{zahl(summen['ruestzeit_abmessung'], 1)} min bei {zahl(sa, 2)} €/h){wand_txt}"
                     if summen.get("ruesten_abmessung_eur") is not None else
                     f"{summen['abmessungen']} × {zahl(summen['ruestzeit_abmessung'], 1)} min / 60 × {zahl(sa, 2)} €/h"
                     + wand_txt,
                     "Angebot (Vorgabe Einstellungen)", sid=sid, satz_=sa))
    sid, sw = satz["Stangenwechsel"]
    n_sn = summen.get("beladungen_sn", 0)
    ws = summen.get("stangenwechsel_s", n_stangen * summen["stangenwechsel"])
    formel = f"{n_stangen - n_sn} × {zahl(summen['stangenwechsel'], 0)} s" if n_stangen > n_sn or not n_sn else ""
    if n_sn:            # Stangen mit fester Schweißnaht-Lage: Stangenwechsel SN
        formel += (" + " if formel else "") + f"{n_sn} × {zahl(summen['stangenwechsel_sn'], 0)} s (SN)"
    if summen.get("beladung_extra_s"):  # Ausrichten, Laden von Hand (Plan ArTube-Unterlagen B5, A4)
        formel += f" + {zahl(summen['beladung_extra_s'], 0)} s Ausrichten/Laden von Hand"
    out.append(zeile("Stangenwechsel", n_stangen, "Stangen", None, ws / n_stangen if n_stangen else summen["stangenwechsel"],
                     ws / 60, summen["stangenwechsel_kosten"], f"{formel} / 3600 × {zahl(sw, 2)} €/h",
                     "Maschine (Snapshot)" if zb["gespeichert"] else "Maschine (Stammdaten)", sid=sid, satz_=sw))
    vorgabe = {z.get("schritt"): z for z in (zb.get("vorgabe_schritte") or [])}
    for e in weitere:
        ges = e["ruest_min"] + e["zeit_s"] / 60 * e["menge"]
        v = vorgabe.get(e["schritt"])
        hand = v is not None and (_n(v.get("ruestzeit")), _n(v.get("zeit"))) != (e["ruest_einzeln"], e["zeit_s"])
        out.append(zeile(e["schritt"], e["menge"], {"Teil": "Teile", "Stange": "Stangen",
                                                    "Position": "Positionen"}[e["bezug"]],
                         e["ruest_min"], e["zeit_s"], ges, ges / 60 * e["satz"],
                         (f"{e['n_ruest']} × {zahl(e['ruest_einzeln'], 1)} min + " if e["ruest_min"] else "")
                         + f"{zahl(e['menge'], 0)} × {zahl(e['zeit_s'], 1)} s = {zahl(ges, 2)} min / 60 × "
                           f"{zahl(e['satz'], 2)} €/h",
                         e.get("quelle") or ("von Hand (Angebot)" if hand else "Vorgabe (Arbeitsschritte)"),
                         art_=e["art"],
                         sid=e["satz_id"], satz_=e["satz"], parallel=e["parallel"], fest=False))
        out[-1].update(ruest_einzeln=e["ruest_einzeln"], n_ruest=e["n_ruest"], ruest_bezug=e["ruest_bezug"])
        if e.get("vorbereitung"):    # Paket D: Materialvorbereitung (eigene Zeile je Material)
            out[-1]["vorbereitung"] = True
            out[-1]["vorbereitung_regel"] = e.get("regel")     # Seite Zeiten: Ändern trifft die Regel im Snapshot
        if "personen" in e:         # Paket B: Besetzung mit mehreren Personen bzw. Helfern (sonst Zeile wie bisher)
            besetzt = (f"{e['personen']} × {zahl(e['satz_person'], 2)}"
                       + (f" + {e['helfer']} Helfer × {zahl(e['satz_helfer'], 2)}" if e["helfer"] else ""))
            out[-1].update(personen=e["personen"], helfer=e["helfer"], satz_helfer_id=e["satz_helfer_id"],
                           satz_helfer=e["satz_helfer"], satz_person=e["satz_person"],
                           personen_min=ges * (e["personen"] + e["helfer"]),
                           formel=out[-1]["formel"].replace(f"× {zahl(e['satz'], 2)} €/h", f"× ({besetzt}) €/h"))
    n_pos, prog_min = summen["positionen"], summen.get("programmierung_min")
    if prog_min is None:        # verschicktes Angebot vor 0.8.22: festgeschriebener Betrag je Position ohne Zeit
        out.append(zeile("Programmierung", n_pos, "Positionen", None, None, None, summen["programmierung"],
                         f"{n_pos} × {zahl(summen.get('programmierung_position', 0), 2)} € je Position (ohne Zuschläge)",
                         "festgeschrieben: Betrag je Position (vor 0.8.22)", art_="Pauschale"))
    else:
        sid, sp = satz["Programmierung"]
        hand = summen.get("programmierung_hand", 0)
        quelle = (f"{zahl(_n(summen.get('programmierung_grund')), 1)} min je Position + "
                  f"{zahl(summen.get('programmierung_kontur', 0), 1)} min je Innenkontur"
                  + (f"; von Hand bei {hand} Pos." if hand else "")
                  + (f"; gleiches Teil in {summen['programmierung_gleich']} Pos. einmal programmiert"
                     if summen.get("programmierung_gleich") else ""))
        out.append(zeile("Programmierung", n_pos, "Positionen", None, prog_min * 60 / n_pos if n_pos else None, prog_min,
                         summen["programmierung"],
                         f"{zahl(prog_min, 1)} min / 60 × {zahl(sp, 2)} €/h (ohne Zuschläge)",
                         quelle if sp or not prog_min else f"Stundensatz {sid} fehlt (0 €/h)",
                         art_=(art.get("Programmierung") or {}).get("art") or "Personal",
                         sid=sid, satz_=sp, parallel=(art.get("Programmierung") or {}).get("parallel", "ja") == "ja"))
    # Zusatzarbeiten mit eigener Arbeitszeit (Schweißen €/h, Zeitaufwand der Stammdaten) als Personalzeit; der Rest
    # (Festpreise, Material, Fremdleistungen) bleibt ohne Zeit
    za_s = sum(_n(z.get("zusatz_arbeit_s")) * z["stueck"] for z in zl)
    za_k = sum(_n(z.get("zusatz_arbeit_teil")) * z["stueck"] for z in zl)
    out.append(zeile("Zusatzarbeiten mit Zeit", teile, "Teile", None, za_s / teile if teile else None, za_s / 60, za_k,
                     f"{zahl(za_s / 60, 2)} min (Zeit je Teil × Stückzahl), Betrag aus dem Preis der Zusatzarbeit",
                     "Zusatzarbeiten (Sekunden je Teil bzw. Zeitaufwand der Stammdaten)", art_="Personal", parallel=False))
    out.append(zeile("Zusatzarbeiten (€)", teile, "Teile", None, None, None, summen["zusatz"] - za_k,
                     "Menge × Preis je Einheit, ggf. Mindestbetrag", "Stammdaten Zusatzarbeiten", art_="Fremd/Preis"))
    if summen.get("ausschuss_fertigung"):      # Plan B2: Laserzeit der verworfenen Teile (anteilig)
        a = _n(summen.get("ausschuss_satz"))
        out.append(zeile("Ausschuss", teile, "Teile", None, laser_s * a / 100 / teile if teile else None,
                         laser_s * a / 100 / 60, summen["ausschuss_fertigung"],
                         f"{zahl(a, 1)} % auf Laserzeit, Gewinde und Schneidgas", "Einstellungen (Ausschuss)",
                         parallel=False))
    # Schweißbaugruppen: Schweißen und eigene Arbeitsgänge (baugruppe.rechnen), Fremdleistungen ohne Zeit
    bg_min = _n(summen.get("baugruppe_zeit_min"))
    bg_sw = _n(summen.get("baugruppe_schweiss_min"))
    out.append(zeile("Schweißbaugruppen", summen.get("baugruppen", 0), "Baugruppen", None, None, bg_min,
                     _n(summen.get("baugruppe_eigen")), f"{zahl(bg_min, 1)} min Schweißen und Arbeitsgänge je Baugruppe "
                     "× Stückzahl" + (f", davon Schweißen {zahl(bg_sw, 1)} min, Arbeitsgänge {zahl(bg_min - bg_sw, 1)} "
                                      "min" if bg_sw and bg_min else ""),
                     "Schweißbaugruppen (Nahtgruppen, Arbeitsgänge)", art_="Personal", parallel=False))
    out.append(zeile("Schweißbaugruppen Fremdleistung (€)", summen.get("baugruppen", 0), "Baugruppen", None, None, None,
                     _n(summen.get("baugruppe_fremd")), "Fremdleistungen der Baugruppen", "Schweißbaugruppen",
                     art_="Fremd/Preis"))
    return out


def personal_hinweise(zb, zeiten):
    """Paket B (Personal, 11.12.2026): Hinweise auf mögliche Doppelzählung, ohne einen Preis zu ändern.
    D1: der Maschinensatz enthält schon Personal für die ganze Laufzeit und weitere Personalschritte laufen parallel
    zur Maschine (erledigt sie der Bediener, sind sie doppelt bezahlt). D2: 'Materialbereitstellung' je Stange und
    der Stangenwechsel (Laden mit dem Maschinensatz) enthalten beide das Auflegen der Stange."""
    out = []
    p_h = _n((zb.get("maschine") or {}).get("satz_personal"))
    parallel = [z for z in zeiten if not z["fest"] and z["art"] != "Maschine" and z["parallel"]
                and not z.get("vorbereitung") and _n(z["gesamt_min"]) >= 0.005]
    if p_h > 0 and parallel:
        out.append(f"{', '.join(z['schritt'] for z in parallel)} parallel zur Maschine "
                   f"({zeit_text(sum(z['gesamt_min'] for z in parallel))}): der Maschinensatz enthält schon "
                   f"{zahl(p_h, 2)} €/h Bediener für die ganze Laufzeit – erledigt der Bediener diese Schritte, sind "
                   "sie doppelt bezahlt (Arbeitsschritte: Zeit nur für andere Personen eintragen)")
    sw = next((z for z in zeiten if z["schritt"] == "Stangenwechsel"), None)
    mb = next((z for z in zeiten if z["schritt"] == "Materialbereitstellung" and not z["fest"]), None)
    if mb and sw and _n(mb["gesamt_min"]) >= 0.005 and _n(sw["gesamt_min"]) >= 0.005 and mb["einheit"] == "Stangen":
        out.append("Materialbereitstellung je Stange und Stangenwechsel enthalten beide das Auflegen der Stange – "
                   "in der Materialbereitstellung nur Holen und Bereitstellen ansetzen")
    if mb and _n(mb["gesamt_min"]) >= 0.005 and any(z.get("vorbereitung") for z in zeiten):
        out.append("Materialbereitstellung und Materialvorbereitung (Auspacken) zugleich: Auspacken nicht zusätzlich "
                   "in der Materialbereitstellung ansetzen")
    return out


def zeiten_text(k, summen=None):
    """Zeiten in einer Zeile (Kalkulation-PDF, Reiter Zeiten): Maschine (davon Rüsten, mit summen auch davon
    mannlos), Personal (davon parallel), Arbeitszeit gesamt, Durchlaufzeit, Ø je Teil und Arbeitskosten.
    k = zeit_summen(...)."""
    ml = mannlos_minuten(summen)
    teile = [f"Maschinenzeit {zeit_text(k['maschine_min'])}"
             + (f" (davon Rüsten {zeit_text(k['ruest_maschine_min'])})" if k.get("ruest_maschine_min") else "")
             + (f", davon mannlos {zeit_text(ml)}" if ml else ""),
             f"Personalzeit {zeit_text(k['personal_min'])}"
             + (f" (davon parallel {zeit_text(k['parallel_min'])})" if k.get("parallel_min") else "")
             + (f", {zeit_text(k['personen_min'])} Personenzeit" if abs(k.get("personen_min", k["personal_min"])
                                                                         - k["personal_min"]) >= 0.005 else "")
             + (f" (davon Helfer {zeit_text(k['helfer_min'])})" if k.get("helfer_min") else ""),
             f"Arbeitszeit gesamt {zeit_text(k['bearbeitung_min'])}",
             f"Durchlaufzeit {zeit_text(k['durchlauf_min'])} (Maschine + Personal, das nicht parallel läuft)"]
    if k.get("vorbereitung_min"):
        teile.insert(2, f"Materialvorbereitung {zeit_text(k['vorbereitung_min'])}")
    if k.get("je_teil_min"):
        teile.append(f"Ø je Teil {zeit_text(k['je_teil_min'])}")
    teile.append(f"Arbeitskosten {zahl(k['arbeitskosten'])} €")
    return " · ".join(teile)


def schritt_sichtbar(z):
    """Arbeitsschritt zeigen (Programm, PDF, CSV): Laser schneiden immer, sonst nur mit Zeit oder Kosten."""
    return z["schritt"] == "Laser schneiden" or abs(z["gesamt_min"] or 0) >= 0.005 or abs(z["kosten"] or 0) >= 0.005


def schritt_texte(z):
    """Anzeigetexte eines Arbeitsschritts: Menge, Rüstzeit, Zeit je Einheit, Gesamtzeit, Stundensatz."""
    menge = f"{zahl(z['menge'], 0)} {z['einheit']}" if z["menge"] is not None else ""
    if not z["ruest_min"]:
        ruest = "–" if z["fest"] else "0 min"
    elif z.get("n_ruest", 1) > 1:
        ruest = f"{z['n_ruest']} × {zeit_text(z['ruest_einzeln'])}"
    else:
        ruest = zeit_text(z["ruest_min"])
    zeit = ("–" if z["fest"] else "0 s") if z["zeit_einheit_s"] is None else f"{zahl(z['zeit_einheit_s'], 1)} s"
    gesamt = zeit_text(z["gesamt_min"]) if z["gesamt_min"] is not None else "ohne Zeit"
    satz = (zahl(z["satz"], 2) + (f" ({z['satz_id']})" if z["satz_id"] else "")) if z["satz"] is not None else "–"
    if "personen" in z and z["satz"] is not None:     # Paket B/E: Satz der Besetzung, nicht wie ein Einzelsatz
        satz = (f"{zahl(z['satz'], 2)} ({z['personen']} × {zahl(z['satz_person'], 2)} {z['satz_id'] or ''}".rstrip()
                + (f" + {z['helfer']} Helfer × {zahl(z['satz_helfer'], 2)}" if z["helfer"] else "") + ")")
    return menge, ruest, zeit, gesamt, satz


def mannlos_minuten(summen):
    """Paket E: mannlose Laserminuten aus der Preisschicht (J3 bzw. Betriebsart „mannlos freigegeben“), sonst 0."""
    return 60 * _n((summen or {}).get("mannlos_h")) if (summen or {}).get("mannlos") else 0.0


def mannlos_text(summen):
    """Paket E: 'davon mannlos … (… € /h), beim Bediener …' für Zeiten-Seite und internes PDF, leer ohne mannlos."""
    ml = mannlos_minuten(summen)
    if not ml:
        return ""
    t = f"{zeit_text(ml)} mit {zahl(_n(summen.get('mannlos_satz')), 2)} €/h"
    if summen.get("mannlos_gebunden_h") is not None:
        t += f"; Laserzeit beim Bediener {zeit_text(60 * _n(summen.get('mannlos_gebunden_h')))}"
    return t


def zeit_summen(zeiten, teile=None):
    """Kennzahlen aus arbeitszeiten(): Minuten und Kosten nach Art, Durchlaufzeit (parallele Personalzeit nicht
    addiert). Dazu für die Aufschlüsselung: gruppen = [(Art, [Arbeitsschritte mit Zeit oder Kosten])] für Maschine und
    Personal, Rüstzeit je Art (steckt in deren Zeit), parallele Personalzeit und mit teile die Zeit je Teil."""
    mit = [z for z in zeiten if z["gesamt_min"] is not None]
    m = lambda bed: sum(z["gesamt_min"] for z in mit if bed(z))
    k = lambda bed: sum(z["kosten"] for z in mit if bed(z))
    maschine = lambda z: z["art"] == "Maschine"
    personal = lambda z: z["art"] != "Maschine"
    gesamt = m(lambda z: True)
    return dict(maschine_min=m(maschine), personal_min=m(personal), ruest_min=sum(_n(z["ruest_min"]) for z in mit),
                ruest_maschine_min=sum(_n(z["ruest_min"]) for z in mit if maschine(z)),
                ruest_personal_min=sum(_n(z["ruest_min"]) for z in mit if personal(z)),
                parallel_min=m(lambda z: personal(z) and z["parallel"]),
                bearbeitung_min=gesamt, je_teil_min=gesamt / teile if teile else None,
                durchlauf_min=m(maschine) + m(lambda z: personal(z) and not z["parallel"]),
                # Paket B: Personenminuten (Zeit × Personen und Helfer; Schritte ohne Angabe mit 1 Person), Helfer
                personen_min=sum(z.get("personen_min", z["gesamt_min"]) for z in mit if personal(z)),
                helfer_min=sum(z["gesamt_min"] * z.get("helfer", 0) for z in mit),
                vorbereitung_min=m(lambda z: z.get("vorbereitung")),       # Paket D/E: Materialvorbereitung
                arbeitskosten=k(lambda z: True), maschinenkosten=k(maschine), personalkosten=k(personal),
                sonstige=sum(z["kosten"] for z in zeiten if z["gesamt_min"] is None),
                gruppen=[(art, [z for z in mit if (maschine(z) if art == "Maschine" else personal(z))
                                and (abs(z["gesamt_min"]) >= 0.005 or abs(z["kosten"] or 0) >= 0.005)])
                         for art in ZEITARTEN])


KOSTENARTEN = (
    # (Bezeichnung, Schlüssel in summen, fett) in Rechenreihenfolge
    ("Material", "material", False), ("Schrotterlös Verschnitt", "schrott", False),
    ("Laser schneiden", "laser_schneiden", False), ("Schneidgas", "schneidgas", False), ("Gewinde", "gewinde", False),
    ("Rüsten Maschine", "ruesten_maschine", False), ("Rüsten je Abmessung", "ruesten_abmessungen", False),
    ("Stangenwechsel", "stangenwechsel_kosten", False), ("Weitere Arbeitsschritte", "arbeitsschritte", False),
    ("Zusatzarbeiten", "zusatz", False), ("Handling Kundenmaterial", "handling_beistellung", False),
    ("Qualität (Prüfplan)", "qualitaet", False),
    ("Schweißbaugruppen: Schweißen und Arbeitsgänge", "baugruppe_eigen", False),
    ("Schweißbaugruppen: Fremdleistungen", "baugruppe_fremd", False), ("Ausschuss", "ausschuss", False),
    ("Lagerzins bevorratetes Material", "lagerzins", False), ("Zuschlag Material", "zuschlag_material", False), ("Zuschlag Fertigung", "zuschlag_fertigung", False),
    ("Zuschlag Fremdleistung", "zuschlag_fremdleistung", False), ("Herstellkosten", "herstell", True),
    ("Programmierkosten", "programmierung", False), ("Pauschale je Abmessung", "pauschalen", False),
    ("Angebotsaufschlag", "angebotsaufschlag", False), ("Zukaufteile (Einstand)", "zukauf_einstand", False),
    ("Aufschlag Zukaufteile", "zukauf_aufschlag", False), ("Selbstkosten", "selbst", True),
    ("Mannlose Laufzeit", "mannlos", False), ("Neuteil-Zuschlag", "neuteil", False),
    ("Verpackung", "verpackung", False), ("Finanzierung", "finanzierung", False),
    ("Gewinn", "gewinn", False), ("Zuschlag Angebotsregeln", "regel", False), ("Fracht", "fracht", False),
    ("Frachtfrei", "frachtfrei", False),
    ("Rabatt", "rabatt", False), ("Rundung", "rundung", False), ("Skonto", "skonto", False),
    ("Anhebung auf Mindestpreis", "mindestpreis_anhebung", False),
    ("Musterkosten weiterer Abrufe", "muster_spaeter", False),
    # Zusatzarbeiten flexibel (Patrick 23.11.2026): allgemeine Zusatzarbeiten des Angebots (zusatz_global.py), eigene
    # Zeilen im Angebot, Verkaufspreis je Einheit × Menge; ohne Einträge 0
    ("Allgemeine Zusatzarbeiten", "zusatz_global", False), ("Verkaufspreis", "verkauf", True))


# Kostenübersicht im Angebot: Gruppen aus Kostenarten (Titel, Schlüssel, Summenzeile); jede Kostenart genau einmal
KOSTEN_GRUPPEN = (
    ("Material", ("material", "schrott", "lagerzins"), False), ("Laser schneiden", ("laser_schneiden", "schneidgas"), False),
    ("Rüsten", ("ruesten_maschine", "ruesten_abmessungen", "stangenwechsel_kosten"), False),
    ("Zusätzliche Bearbeitung", ("gewinde", "arbeitsschritte", "zusatz", "handling_beistellung", "qualitaet"),
     False),
    ("Schweißbaugruppen", ("baugruppe_eigen", "baugruppe_fremd"), False), ("Ausschuss", ("ausschuss",), False),
    ("Zuschläge", ("zuschlag_material", "zuschlag_fertigung", "zuschlag_fremdleistung"), False),
    ("Herstellkosten", ("herstell",), True), ("Programmierkosten", ("programmierung",), False),
    ("Pauschalen und Aufschläge", ("pauschalen", "angebotsaufschlag"), False),
    ("Zukaufteile", ("zukauf_einstand", "zukauf_aufschlag"), False),
    ("Selbstkosten", ("selbst",), True),
    ("Laufzeit, Neuteil, Verpackung, Finanzierung", ("mannlos", "neuteil", "verpackung", "finanzierung"), False),
    ("Gewinn", ("gewinn",), False), ("Angebotsregeln", ("regel",), False), ("Fracht", ("fracht",), False),
    ("Kundenkonditionen und Rundung", ("frachtfrei", "rabatt", "rundung"), False),
    ("Skonto", ("skonto",), False), ("Mindestpreis", ("mindestpreis_anhebung",), False),
    ("Muster: Anteil weiterer Abrufe", ("muster_spaeter",), False),
    ("Allgemeine Zusatzarbeiten", ("zusatz_global",), False), ("Verkaufspreis", ("verkauf",), True))
assert sorted(n for _, ns, _ in KOSTEN_GRUPPEN for n in ns) == sorted(n for _, n, _ in KOSTENARTEN)


def kostenarten(summen, einst):
    """[(Bezeichnung mit Mengenangabe, Betrag, fett)] aller Kostenarten des Angebots, einzeln."""
    z = lambda w, st=1: zahl(w, st)
    davon = [f"{t} {z(summen.get(n, 0), 2)} €" for t, n in (("Gravur Anbauteile", "gravur_anbau"),
                                                           ("Prüfzeit Anbauteile", "pruefung_anbau"))
             if summen.get(n)]
    zusatz = {
        "laser_schneiden": ((f" (davon {', '.join(davon)})" if davon else "")
                            + (f" (berechnete Zeit × Faktor Laserzeit {z(summen['faktor_laserzeit'], 2)})"
                               if abs(_n(summen.get("faktor_laserzeit")) - 1) > 1e-9 and summen.get("faktor_laserzeit")
                               else "")),
        # Plan X5: davon Rüsten je Los, Personal und Maschine (nur gesetzte)
        "zusatz": zusatz_davon(summen),
        "qualitaet": (f" ({zahl(summen.get('qualitaet_min', 0), 1)} min Messen von Hand, Erstmuster und Protokoll)"
                      if summen.get("qualitaet") else ""),
        "ruesten_maschine": f" ({z(summen['ruestzeit'])} min"
                            + (f", {summen['laeufe']} Läufe: Muster getrennt" if summen.get("laeufe", 1) > 1 else "") + ")",
        "ruesten_abmessungen": f" ({summen['abmessungen']} × {z(summen['ruestzeit_abmessung'])} min"
                               + (f" + {summen['abmessungen_sonder']} × {z(summen['ruestzeit_sonder'])} min RP-/"
                                  "Sonderprofil" if summen.get("abmessungen_sonder") else "")
                               + (f" + {summen['formen_weitere']} × {z(summen['ruestzeit_form'])} min weitere "
                                  "Profilform" if summen.get("formen_weitere") else "") + ")",
        "ausschuss": f" ({z(summen.get('ausschuss_satz', 0))} % auf Material und Laserzeit"
                     + (f"; {summen['ausschuss_regel_n']} Position(en) mehr nach Regel" if summen.get("ausschuss_regel_n")
                        else "") + ")",
        "schrott": " (Gutschrift für den Verschnitt)",
        "lagerzins": f" ({z(summen.get('lagerzins_satz', 0))} % p. a., Abruf-Angebot mit Jahresbedarf)",
        "programmierung": (f" (Anteil je Abruf von {z(summen.get('programmierung_voll', 0), 2)} € einmalig, auf die "
                           "Jahresmenge umgelegt)" if summen.get("abruf") and summen.get("programmierung_voll") else ""),
        "stangenwechsel_kosten": f" ({summen['beladungen']} × {z(summen['stangenwechsel'])} s)",
        "zuschlag_material": f" ({z(100 * _n(einst.get('zuschlag_material')))} %)",
        "zuschlag_fertigung": (f" ({z(100 * _n(einst.get('zuschlag_fertigung')))} %"
                               + (f" + Eilzuschlag {z(summen.get('eilzuschlag_satz', 0))} % = "
                                  f"{z(summen.get('eilzuschlag', 0), 2)} €" if summen.get("eilzuschlag") else "") + ")"),
        "zuschlag_fremdleistung": f" ({z(100 * _n(einst.get('zuschlag_fremdleistung')))} %)",
        "gewinn": f" ({z(100 * _n(summen['gewinn_satz'] if summen.get('gewinn_gestaffelt') else einst.get('gewinn')))} %"
                  + (" gestaffelt" if summen.get("gewinn_gestaffelt") else "") + " auf "
                  + (f"Herstellkosten {z(summen.get('herstell', 0), 2)} €)" if summen.get("gewinn_basis") == GEWINN_HERSTELL
                     else f"Selbstkosten {z(summen.get('selbst', 0), 2)} €)")
                  + (f", Material {z(summen['gewinn_material_satz'])} %" if summen.get("gewinn_material_satz") is not None
                     else ""),
        "skonto": f" ({z(summen.get('skonto_satz', 0))} % eingerechnet)",
        "mannlos": (f" ({z(summen.get('mannlos_h', 0), 1)} h mit {z(summen.get('mannlos_satz', 0), 2)} €/h"
                    + (f", {z(summen['mannlos_gebunden_h'], 1)} h Laser beim Bediener"
                       if summen.get("mannlos_gebunden_h") is not None else "") + ")"
                    if summen.get("mannlos") else ""),
        "neuteil": f" ({z(summen.get('neuteil_satz', 0))} % auf Material und Laser)" if summen.get("neuteil") else "",
        "regel": f" ({', '.join(summen.get('regel_namen') or ())})" if summen.get("regel") else "",
        "verpackung": (f" ({summen.get('verpackung_text')})" if summen.get("verpackung") else "")
                      + (" – Achtung: " + "; ".join(summen["verpackung_hinweise"])
                         if summen.get("verpackung_hinweise") else ""),
        "finanzierung": (f" ({z(summen.get('finanzierung_satz', 0))} % p. a. für "
                         f"{z(summen.get('finanzierung_tage', 0), 0)} Tage)" if summen.get("finanzierung") else ""),
        "frachtfrei": (f" (frei ab {z(summen.get('frachtfrei_ab', 0), 2)} € Warenwert)" if summen.get("frachtfrei")
                       else ""),
        "rabatt": f" ({z(summen.get('rabatt_satz', 0))} %)" if summen.get("rabatt") else "",
        "rundung": f" ({summen.get('rundung_art')})" if summen.get("rundung") else "",
        "pauschalen": f" ({summen['abmessungen']} × {z(_n(einst.get('pauschale_abmessung')), 2)} €"
                      + (f", dazu Werkszeugnis 3.1 {summen['abmessungen']} × {z(_n(einst.get('zeugnis_preis')), 2)} €"
                         if summen.get("zeugnisse") else "") + ")",
        "muster_spaeter": " (Musterwert, der mit den übrigen Abrufen der Jahresmenge bezahlt wird)",
        "mindestpreis_anhebung": (f" (kalkuliert {z(summen.get('verkauf_kalkuliert', 0), 2)} €, Mindestpreis "
                                  f"{z(summen.get('mindestpreis', 0), 2)} € netto)" if summen.get("mindestpreis_gilt")
                                  else ""),
        "zusatz_global": (f" ({summen.get('zusatz_global_n', 0)} Einträge, Verkaufspreis; interne Kosten "
                          f"{z(summen.get('zusatz_global_kosten', 0), 2)} €)" if summen.get("zusatz_global") else ""),
        "verkauf": muster_text(summen)}
    return [(t + zusatz.get(n, ""), summen.get(n, 0.0), fett) for t, n, fett in KOSTENARTEN]


def zusatz_davon(summen):
    """Zusatz zur Kostenart Zusatzarbeiten (Plan X5): ' (davon Personal … €, Maschine … €; darin Rüsten je Los … €)',
    nur gesetzte Teile; Rüsten steckt in Personal/Maschine der jeweiligen Zeitart."""
    t = [f"{n} {zahl(summen[k], 2)} €" for n, k in (("Personal", "zusatz_personal"), ("Maschine", "zusatz_maschine"))
         if abs(_n(summen.get(k))) >= 0.005]
    r = _n(summen.get("zusatz_ruesten"))
    if not t and abs(r) < 0.005:
        return ""
    return " (" + ("davon " + ", ".join(t) if t else "") + ("; " if t and abs(r) >= 0.005 else "") + \
        (f"darin Rüsten je Los {zahl(r, 2)} €" if abs(r) >= 0.005 else "") + ")"


def muster_text(summen):
    """' (davon Musterteile 181,06 €, auf die Serie umgelegt)' bzw. '… als Musterkosten einmalig'; leer ohne Muster."""
    if not summen.get("muster_positionen"):
        return ""
    wie = ("als eigene Zeile Musterkosten einmalig" + (" (keine Serienposition)" if summen.get("muster_ohne_serie") else "")
           if summen.get("muster_zeile") else
           f"je Abruf {zahl(summen.get('muster_umgelegt', 0), 2)} € auf die Jahresmenge umgelegt" if summen.get("abruf")
           else "auf die Serie umgelegt")
    return f" (davon Musterteile {zahl(summen.get('muster_betrag', 0), 2)} €, {wie})"


def eingeplant_je_position(ergebnis):
    """{Bezug (schluessel): Anzahl eingeplanter Teile}"""
    n = {}
    for s in (ergebnis or {}).get("stangen", []):
        for t in s["teile"]:
            n[t["ref"]] = n.get(t["ref"], 0) + 1
    return n


def stangenmuster(ergebnis):
    """Gleich belegte Stangen zusammenfassen (Profil, Werkstoff, Stangenlänge, gleiche Teile in gleicher
    Reihenfolge und Lage), für Werkstattpapier und Stangenbild. Ergebnis: [(Stange, [Nummern])]."""
    muster = {}
    for s in (ergebnis or {}).get("stangen", []):
        schl = (gruppe_der_stange(s), s["stange"],
                tuple((t["ref"], t["laenge"], t["lage"]) for t in s["teile"]))
        muster.setdefault(schl, (s, []))[1].append(s["nr"])
    return list(muster.values())


def auswertung_zeilen(ergebnis, sw):
    """Auswertung je Gruppe mit Materialbedarf, Teilelänge und Verschnitt [m].
    sw = stangen_werte(...)"""
    out = []
    je_gruppe = {}          # Stangen je Gruppe einmal einteilen statt je Auswertungszeile alle (Plan A2, 04.11.2026)
    for s, w in zip(ergebnis["stangen"], sw):
        je_gruppe.setdefault(gruppe_der_stange(s), []).append((s, w))
    for a in ergebnis["auswertung"]:
        st_g = je_gruppe.get(gruppe_der_stange(a), [])
        bedarf = sum(s["stange"] for s, _ in st_g) / 1000
        laenge = sum(w["summe"] for _, w in st_g) / 1000
        out.append(dict(a, bedarf=bedarf, laenge=laenge, verschnitt=bedarf - laenge,
                        ausnutzung=laenge / bedarf if bedarf else 0))
    return out
