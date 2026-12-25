"""Schneidweg-Rechner für Positionen ohne STEP-Datei: Enden (gerade oder Gehrung), Bohrungen, Langlöcher,
Rechteckausschnitte, Schlitze und sonstige Konturen tabellarisch eingeben; das Programm rechnet Schnittlängen,
Einstiche und Hüllmaße und schreibt sie in die vorhandenen Felder der Position (Schneidweg, Einstiche,
Anfangs-/Endschnitt, Innenkonturen, Konturliste und Konturklassen). Die Schneidzeit rechnet danach wie immer
rechnen.schneidzeit mit den Schneiddaten der Maschine; einen eigenen Zeitansatz gibt es hier nicht.

Die Eingaben stehen als JSON in positionen.technik, damit der Dialog sie wieder anzeigt:
  {quelle: 'Schneidweg-Rechner', a: {winkel, achse, sattel, richtung}, b: {…}, gravur,
   konturen: [{art, anzahl, d | d, D | l, b | b, h, r | laenge, huelle | punkte, x, abstand, seite, q, text}]}
x = Lage der (ersten) Kontur ab Anfang [mm], abstand = Muster längs, seite = Fläche bzw. Winkel (Rundrohr),
q = Versatz quer zur Flächenmitte [mm]; alles nur für die Skizze (skizze.py), nicht für den Schneidweg.
umriss = echter Umriss einer Sonderkontur oder Gravur [[dx längs, ds am Umfang], …] um ihre Mitte, auch über
mehrere Flächen (STEP-Import); waende = beteiligte Seiten; tiefe = Tiefe einer Gravur [mm]. Ein Ende kann
umriss = [[s am Umfang, Abstand vom Ende], …] haben (komplexes Ende aus dem STEP-Import, nur für die Abwicklung).

Formeln (Maße in mm, Winkel = Abweichung von rechtwinklig in Grad, 0 = gerader Schnitt):
- gerades Ende: optimierung.schnittlaenge (Rohre Außenumfang, offene Profile halber Umfang)
- Gehrung Rundrohr: Ellipse mit Halbachsen r und r / cos α (Umfang nach Ramanujan)
- Gehrung aller anderen Profile: gerade Schnittlänge zerlegt in Anteil Höhe H und Anteil Breite W (zerlegung);
  die gekippte Richtung wird mit 1 / cos α gestreckt: über Höhe H / cos α + W, über Breite H + W / cos α.
  RP-Profil: Kontur aus der RP-Bibliothek in der gekippten Richtung gestreckt (rp_profile.schnitt_gehrung)
  Unbekannte Profilform: gerade Schnittlänge / cos α (Schätzung, als solche gekennzeichnet)
- Ausklinkung (Sattelschnitt) Rundrohr Ø d rechtwinklig auf Rundrohr Ø D: Länge der Schnittkurve numerisch
- Bohrung π × d; Senkung π × d (der Laser schneidet die Bohrung, das Senken auf Ø D ist eine Zusatzarbeit);
  Flowdrill 0 (nur Markierung, siehe unten);
  Langloch 2 × (l − b) + π × b; Rechteck 2 × (b + h) − 8 r + 2 π r; Schlitz (offen, vom Rand) 2 × l + b;
  Ausklinkung am Ende (Rechteck, offen zum Ende, Ecken innen mit r) 2 × (l − r) + (b − 2 r) + π r, der Endschnitt
  wird dafür nicht gekürzt (zur sicheren Seite); sonstige Kontur und Sonderkontur (freie Form, auch über mehrere
  Flächen): Länge wie eingegeben bzw. gemessen; Gravur: nicht im Schneidweg, ihre Länge zählt zur Gravur. Jede Innenkontur 1 Einstich, jedes Ende
  rechnen.einstiche_ende(Profilform) Einstiche.
V-Ausschnitt (Knickrahmen, knickrahmen.py): Maße aus dem Profil und der Stegwand (Spalte Seite),
  2 × b + 4 × (h − s) / cos(β/2) (+ 2 π d Freistich), 1 Einstich; Block 'knickrahmen' = Schenkel des Rahmens, daraus
  die gestreckte Länge (Ergebnis 'laenge').
Hüllmaß (für die Konturklassen klein/mittel/groß): Bohrung und Senkung d, Ausklinkung max(l, b), Langloch l, Rechteck max(b, h), Schlitz max(l, b),
sonstige Kontur wie eingegeben (leer = groß), Polygon größte Ausdehnung in x oder y.
Flowdrill: Kernloch Ø d, nicht im Schneidweg (der Laser markiert nur; Gravur bzw. Loch Ø 0,5 kommt über das Bohrbild
dazu, bohrbild.py). Gewinde je Konturzeile (Bohrung, Flowdrill): gewinde fehlt = Vorschlag nach dem Kernloch,
'' = kein Gewinde, sonst das Gewinde. Was im Rechner eingegeben wird, übernimmt die Position als bestätigt
(bohrbild.aus_rechner): Gewinde, Senken, Flowdrill und Bohren (Bohrung < 0,7 × Wand) mit Anzahl und Preis je Stück.
"""
import json
import math

from . import dreid, naht, optimierung as opt, rp_profile
from .stammdaten import flaeche_wirksam
from .zahlen import float_oder_0 as _z  # Audit 26.11.2026 R-01: gemeinsame Hilfsfunktion

QUELLE = "Schneidweg-Rechner"
QUELLE_STEP = "STEP-Import"         # Konturen aus der STEP-Messung (Lage, gemessene Schnittlängen)
BOHRUNG, LANGLOCH, RECHTECK, SCHLITZ, POLYGON, SONSTIGE = ("Bohrung", "Langloch", "Rechteck", "Schlitz", "Polygon",
                                                          "sonstige Kontur")
SENKUNG, AUSKLINKUNG, FLOWDRILL = "Senkung", "Ausklinkung", "Flowdrill"
SONDERKONTUR, GRAVUR = "Sonderkontur", "Gravur"
TEXT_GRAVUR = "Text-Gravur"             # Text (Spalte Bemerkung) in Einstrich-Schrift (gravur_text), z. B. Artikelnr.
GRAVUREN = (GRAVUR, TEXT_GRAVUR)        # nur Gravur, nie im Schneidweg
V_AUSSCHNITT = "V-Ausschnitt"           # Knickrahmen (knickrahmen.py): Seite = Stegwand, Maße aus dem Profil
# Plan 3D-Editor G4: Raster aus Bohrungen (bzw. Langlöchern, Eigenschaft lang) als eine Zeile; Anzahl = Löcher je Reihe,
# Abstand = Teilung längs, Reihen quer mit Teilung quer, Eigenschaft versetzt = jede 2. Reihe um die halbe Teilung
LOCHFELD = "Lochfeld"
# Plan 3D-Editor G2: Loch für ein Gegenrohr, das durch die Wand geht bzw. auf ihr endet (durchdringung); Lage x =
# Kreuzungspunkt der Achsen, Versatz quer (Spalte quer, Rundrohr Eigenschaft versatz), beide Wände = durchgehend
DURCHBRUCH = "Durchbruch"
# CAD-Entwicklungsplan Paket 4 (Patrick 12.11.2026): Ausklinkung mit einstellbarer Tiefe. Kontur auf der Fläche
# (Eigenschaften kontur_form: Rechteck, Rund, Langloch, Polygon; eckradius; eckpunkte), Maß tiefe senkrecht in das Profil, Eigenschaft umgekehrt =
# von der Gegenseite; Umriss über die Seitenwände aus dem Profil (ausschnitt.umriss, ausschnitt_ergaenzen)
AUSSCHNITT = "Ausschnitt mit Tiefe"
ARTEN = (BOHRUNG, SENKUNG, FLOWDRILL, LANGLOCH, RECHTECK, SCHLITZ, AUSKLINKUNG, AUSSCHNITT, POLYGON, LOCHFELD,
         DURCHBRUCH, SONDERKONTUR, SONSTIGE, GRAVUR, TEXT_GRAVUR, V_AUSSCHNITT)
MIT_FASE = (RECHTECK, AUSKLINKUNG)      # Ecken gerundet (Maß r) oder gefast (Eigenschaft fase, Plan 3D-Editor G6)
MIT_UMRISS = (SONDERKONTUR, GRAVUR)     # Konturarten mit echtem Umriss (umriss, waende, tiefe)
MIT_GEWINDE = (BOHRUNG, FLOWDRILL)      # Konturarten mit Spalte Gewinde (gewinde: fehlt = nach Kernloch, '' = keins)
# Maße je Art: (Schlüssel, Titel) in der Eingabetabelle
MASSE = {BOHRUNG: (("d", "Ø d"),), SENKUNG: (("d", "Bohrung Ø d (geschnitten)"), ("D", "Senk-Ø D (Zusatzarbeit)")),
         FLOWDRILL: (("d", "Kernloch Ø d (Flowdrill)"),),
         LANGLOCH: (("l", "Länge l"), ("b", "Breite b")),
         RECHTECK: (("b", "Breite b"), ("h", "Höhe h"), ("r", "Eckradius r")),
         SCHLITZ: (("l", "Tiefe l"), ("b", "Breite b")),
         AUSKLINKUNG: (("l", "Länge l ab Ende"), ("b", "Breite b"), ("r", "Eckradius r")),
         POLYGON: (("punkte", "Eckpunkte x,y; x,y; … [mm]"),),
         SONDERKONTUR: (("laenge", "Schnittlänge"), ("huelle", "Hüllmaß")),
         SONSTIGE: (("laenge", "Schnittlänge"), ("huelle", "Hüllmaß")),
         GRAVUR: (("laenge", "Gravurlänge"),),
         TEXT_GRAVUR: (("hoehe", "Schrifthöhe h"), ("winkel", "Winkel [°]")),
         V_AUSSCHNITT: (("beta", "Knickwinkel β [°]"), ("freistich", "Freistich-Ø (0 = ohne)")),
         LOCHFELD: (("d", "Ø d (Langloch: Breite)"), ("reihen", "Reihen quer"), ("teilung_q", "Teilung quer")),
         AUSSCHNITT: (("b", "Länge längs b (rund: Ø)"), ("h", "Breite quer h"), ("tiefe", "Tiefe t ins Profil")),
         DURCHBRUCH: (("d", "Gegenrohr Ø bzw. Breite quer"), ("t", "Gegenrohr Tiefe längs (leer = rund)"),
                      ("winkel", "Winkel zur Wand [°] (0 = rechtwinklig)"))}
ACHSEN = ("über Höhe", "über Breite")      # Gehrung (außer Rundrohr): welche Richtung gekippt wird
# Schrägschnitt zweiachsig: die Schnittebene kippt über Höhe und Breite zugleich (winkel_h, winkel_b); winkel ist dann
# der Gesamtwinkel der Ebene (Kopf in 3D, Skizze), gesamtwinkel
ACHSE_ZWEI = "über Höhe und Breite"
ACHSEN_WAHL = ACHSEN + (ACHSE_ZWEI,)
# 3D-Ende aus dem STEP-Import (mehrere Ebenen, Zylinder): Flächen der Messung (flaechen, huelle), ende_3d
FORM_3D = "komplex"
# Gehrung bei Rund-, Quadrat- und Rechteckrohr: Seite, an der das Teil an diesem Ende am längsten ist (Blick von
# Ende A, 0° oben, 90° rechts; Rechteckrohr mit der Breitseite oben). Damit legt die Optimierung Gehrungen
# ineinander (positionen.a_ende/b_ende). "automatisch" (gespeichert None): die Richtung folgt aus "gekippt über"
# (angenommene_richtung), die Optimierung darf das Teil frei drehen.
AUTOMATISCH = "automatisch"
RICHTUNGEN = {AUTOMATISCH: None, "länger oben (0°)": 0, "länger rechts (90°)": 90,
              "länger unten (180°)": 180, "länger links (270°)": 270}
MIT_RICHTUNG = ("Rundrohr", "Quadratrohr", "Rechteckrohr")
OHNE_HUELLE = 9999.0        # sonstige Kontur ohne Hüllmaß: in der Konturliste als groß


def lesen(text):
    """Eingaben aus positionen.technik (JSON) oder leere Eingaben."""
    try:
        d = json.loads(text) if text else {}
    except (TypeError, ValueError):
        d = {}
    if not isinstance(d, dict):
        d = {}
    d.setdefault("a", {})
    d.setdefault("b", {})
    d.setdefault("konturen", [])
    return enden_2d(d)


def sonder_3d(z, mit_3d):
    """Sonderkontur aus der STEP mit schräger Schnittfläche zwischen 2D und 3D umstellen (Patrick 30.11.2026: 3D für
    alle Konturen; vorher ging 3D nur, wenn das Häkchen schon beim Import gesetzt war). Die Messung liefert den Rand
    außen und innen: mit 3D (Häkchen an Teil und Kontur) gilt der Rand außen wie in der STEP, der Kopf schwenkt um den
    gemessenen Winkel ('umriss' außen, 'umriss_innen'); ohne 3D wird an der Innenkante mit 90° geschnitten ('umriss'
    = Rand innen, 'umriss_step' = Rand außen, Patrick 25.11.2026). Ergebnis: die Zeile (neu, wenn umgestellt)."""
    if not isinstance(z, dict) or z.get("art") != SONDERKONTUR:
        return z
    an = bool(z.get("d3")) and bool(mit_3d)
    if an and z.get("umriss_step") and not z.get("umriss_innen"):
        neu = {k_: v for k_, v in z.items() if k_ not in ("umriss_step", "gemessen_step")}
        neu.update(umriss=z["umriss_step"], umriss_innen=z["umriss"])
        if _z(z.get("gemessen_step")) > 0:
            neu.update(gemessen=z["gemessen_step"], laenge=z["gemessen_step"])
        if not _z(neu.get("schwenk")):      # ältere Importe: Winkel steht nur im Text
            import re
            t = re.search(r"schräg (\d+(?:[.,]\d+)?)°", str(z.get("text") or ""))
            if t:
                neu["schwenk"] = float(t.group(1).replace(",", "."))
        if "ohne 3D an der Innenkante" in str(neu.get("text") or ""):
            neu.pop("text")
        return neu
    if not an and z.get("umriss_innen") and not z.get("umriss_step") and len(z["umriss_innen"]) >= 3:
        ui = z["umriss_innen"]
        neu = {k_: v for k_, v in z.items() if k_ not in ("umriss_innen", "d3")}
        try:
            lg = round(sum(math.dist(ui[i], ui[(i + 1) % len(ui)]) for i in range(len(ui))), 2)
        except (TypeError, ValueError):
            return z
        neu.update(umriss=ui, umriss_step=z.get("umriss"), gemessen=lg, laenge=lg)
        if _z(z.get("gemessen")) > 0:
            neu["gemessen_step"] = z["gemessen"]
        if _z(z.get("schwenk")) and not neu.get("text"):
            from .rechnen import zahl
            neu["text"] = f"schräg {zahl(_z(z['schwenk']), 2)}° in der STEP: ohne 3D an der Innenkante 90°"
        return neu
    return z


def enden_2d(e):
    """Ohne Häkchen „3D-Schnittbearbeitung“ am Bauteil zählt „Gehrung in 3D“ an den Enden nicht: die Gehrung wird in
    2D gerechnet (Innenkante maßhaltig, lange Seite kürzer, Patrick 28.10.2026: Umstellen auf 2D muss überall
    ankommen). Ändert e (Enden ohne 'd3') und gibt es zurück."""
    if isinstance(e, dict) and e.get("d3") is not True:
        for s in ("a", "b"):
            if isinstance(e.get(s), dict) and "d3" in e[s]:
                e[s] = {k: v for k, v in e[s].items() if k != "d3"}
    return e


def ellipse(a, b):
    """Umfang einer Ellipse mit den Halbachsen a, b (Ramanujan II, Fehler < 0,01 % für übliche Gehrungen)."""
    h = ((a - b) / (a + b)) ** 2 if a + b else 0
    return math.pi * (a + b) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))


def radius(profil):
    """Wirksamer Außenradius [mm] von Quadrat-/Rechteckrohr (Stammdaten bzw. Position, leer = Norm), sonst 0."""
    return opt.aussenradius(profil.get("form"), _z(profil.get("a")), _z(profil.get("b")), _z(profil.get("wand")),
                            profil.get("r_aussen"))


def mit_radius(profil, eingaben):
    """Profil mit dem Außenradius aus den Eingaben des Rechners: zuerst der gemessene Eckradius der STEP-Datei
    (eingaben['r_step'], Skizze und 3D wie die STEP; nur solange das Profil das gemessene ist), sonst eingaben['r_aussen'] (Zahl; beim Speichern wird er zum
    Radius des Angebots für Profil + Werkstoff), sonst unverändert."""
    e = eingaben or {}
    if profil.get("form") == "C-Profil" and _z(e.get("c_lippe")) > 0 and not profil.get("lippe") and \
            not anderes_profil(dict(messprofil=e.get("c_lippe_profil")), profil):
        profil = dict(profil, lippe=_z(e["c_lippe"]))       # Abkantung des C-Profils aus der STEP (gemessenes Profil)
    if profil.get("form") == "Flachstahl" and len(e.get("querschnitt_step") or ()) >= 5 and \
            not anderes_profil(dict(messprofil=e.get("querschnitt_step_profil")), profil):
        profil = dict(profil, umriss_step=e["querschnitt_step"])    # Längsfasen der STEP (nur gemessenes Profil)
    f = e.get("fase_step")
    if profil.get("form") in ("Quadratrohr", "Rechteckrohr") and isinstance(f, (int, float)) and \
            not isinstance(f, bool) and f > 0 and not anderes_profil(dict(messprofil=e.get("fase_step_profil")), profil):
        profil = dict(profil, fase_ecke=float(f))       # Ecken gefast statt gerundet (nur Darstellung, gemessen)
    r = e.get("r_aussen")
    if isinstance(e.get("r_step"), (int, float)) and not isinstance(e.get("r_step"), bool) and \
            not anderes_profil(dict(messprofil=e.get("r_step_profil")), profil):
        r = e["r_step"]             # nur für das gemessene Profil (nach einem Profilwechsel der des neuen Profils)
    if isinstance(r, (int, float)) and not isinstance(r, bool) and r >= 0 and profil.get("form") in opt.RADIUS_FORMEN:
        return dict(profil, r_aussen=float(r))
    return profil


def zerlegung(profil):
    """Gerade Schnittlänge eines Profils (außer Rundrohr) als (Anteil Höhe H, Anteil Breite W) [mm], passend zu
    optimierung.schnittlaenge; None für unbekannte Formen. Höhe = Maß a, Breite = Maß b."""
    form, a, b = profil.get("form"), _z(profil.get("a")), _z(profil.get("b"))
    gerade = opt.schnittlaenge(form, a, profil.get("b"), profil.get("wand"), flaeche_wirksam(profil),
                               profil.get("profil_id"), profil.get("r_aussen"), profil.get("wand_max"))
    if gerade <= 0:
        return None
    r = radius(profil)          # Rohre mit Außenradius: nur die geraden Stücke, die Ecken rechnet schraeg
    if form == "Quadratrohr":
        return 2 * (a - 2 * r), 2 * (a - 2 * r)
    if form == "Rechteckrohr":
        return 2 * (a - 2 * r), 2 * ((b or a) - 2 * r)
    if form in ("I-/H-Träger", "T-Profil", "U-Profil", "C-Profil", "L-Profil", "Flachstahl") and 0 < a <= gerade:
        return a, gerade - a           # Steg bzw. Schenkel a in der Höhe, der Rest (Flansche, Dicke) in der Breite
    return None


def sattel(d, D, schritte=720):
    """Länge der Schnittkurve, wenn ein Rundrohr Ø d rechtwinklig auf ein Rundrohr Ø D ≥ d gesetzt wird
    (Ausklinkung / Sattelschnitt), numerisch über den Umfang integriert."""
    r, R = d / 2, D / 2
    if r <= 0 or R < r:
        raise ValueError("Ausklinkung: Ø des Gegenrohrs muss mindestens so groß sein wie das Rohr.")
    lg = 0.0
    for i in range(schritte):
        t = 2 * math.pi * (i + 0.5) / schritte
        z = math.sqrt(max(R * R - (r * math.cos(t)) ** 2, 1e-12))
        dz = r * r * math.cos(t) * math.sin(t) / z
        lg += math.sqrt(r * r + dz * dz) * 2 * math.pi / schritte
    return lg


def gesamtwinkel(w_h, w_b):
    """Neigung der Schnittebene gegen den geraden Schnitt [Grad] aus den Winkeln über Höhe und über Breite."""
    th, tb = math.tan(math.radians(abs(_z(w_h)))), math.tan(math.radians(abs(_z(w_b))))
    return math.degrees(math.atan(math.hypot(th, tb)))


def schraeg(profil, th, tb):
    """Schnittlänge eines ebenen Endes, dessen Ebene mit der Steigung th über Höhe (Maß a) und tb über Breite (Maß b)
    kippt: (mm, schaetzung). Rundrohr: Ellipse mit der Gesamtneigung; RP-Profil: Kontur der Bibliothek je Richtung
    gestreckt; Rohre und offene Profile: Anteil Höhe × √(1 + th²) + Anteil Breite × √(1 + tb²) (zerlegung, exakt für
    achsparallele Kanten); unbekannte Form: gerade Schnittlänge × √(1 + th² + tb²) (Schätzung)."""
    form, a = profil.get("form"), _z(profil.get("a"))
    gerade = opt.schnittlaenge(form, a, profil.get("b"), profil.get("wand"), flaeche_wirksam(profil),
                               profil.get("profil_id"), profil.get("r_aussen"), profil.get("wand_max"))
    if not th and not tb:
        return gerade, False
    if form == "Rundrohr":
        return ellipse(a / 2, a / 2 * math.sqrt(1 + th * th + tb * tb)), False
    rp = rp_profile.daten(profil.get("profil_id")) if form == rp_profile.FORM else None
    if rp:          # über Höhe = Maß A = Breite x des Querschnitts
        return rp_profile.schnitt_schraeg(rp, th, tb), False
    hw = zerlegung(profil)
    if hw:          # Ecken mit Radius: vier Viertelkreise auf der schrägen Ebene = eine Ellipse
        r = radius(profil)
        ecken = ellipse(r, r * math.sqrt(1 + th * th + tb * tb)) if r else 0.0
        return hw[0] * math.sqrt(1 + th * th) + hw[1] * math.sqrt(1 + tb * tb) + ecken, False
    return gerade * math.sqrt(1 + th * th + tb * tb), True


def _endkontur(e):
    """Endkontur eines Endes (endkontur.lesen) oder None."""
    if not isinstance(e, dict) or not e.get("kontur"):
        return None
    from . import endkontur
    return endkontur.lesen(e["kontur"])


def ende(profil, winkel=0.0, achse=ACHSEN[0], gegenrohr=None, kipp=None, gegen=None):
    """Schnittlänge eines Endes: (mm, schaetzung). profil = Stammdaten-Zeile (form, a, b, wand, Fläche);
    gegenrohr = Ø des Rundrohrs, auf das das Ende ausgeklinkt wird (nur Rundrohr, rechtwinklig); kipp = (Winkel über
    Höhe, Winkel über Breite) beim zweiachsigen Schrägschnitt (achse ACHSE_ZWEI), winkel ist dann ohne Bedeutung.
    gegen = Gegenrohr (durchdringung, Plan 3D-Editor G2): rund oder rechteckig, schräg, mit Versatz, auf Rund-,
    Quadrat- und Rechteckrohr; Länge der Schnittkurve aus durchdringung.ende_gegen."""
    form, a = profil.get("form"), _z(profil.get("a"))
    if isinstance(gegen, dict) and _z(gegen.get("d")) > 0:
        from . import durchdringung as dd, skizze as sk
        if abs(_z(winkel)) or achse == ACHSE_ZWEI and kipp is not None and any(_z(k_) for k_ in kipp):
            raise ValueError("Gegenrohr: Gehrungswinkel 0 lassen, den Winkel zum Gegenrohr dort eingeben.")
        return dd.ende_gegen(sk.Querschnitt(profil), gegen)["laenge"], False
    if achse == ACHSE_ZWEI and kipp is not None:
        w_h, w_b = abs(_z(kipp[0])), abs(_z(kipp[1]))
        if max(w_h, w_b) >= 80:
            raise ValueError("Schrägschnitt: Winkel unter 80° eingeben.")
        if _z(gegenrohr):
            raise ValueError("Ausklinkung nur rechtwinklig (Gehrung 0°).")
        return schraeg(profil, math.tan(math.radians(w_h)), math.tan(math.radians(w_b)))
    w = abs(_z(winkel))
    if _z(gegenrohr):
        if form != "Rundrohr":
            raise ValueError("Ausklinkung nur für Rundrohr.")
        if w:
            raise ValueError("Ausklinkung nur rechtwinklig (Gehrung 0°).")
        return sattel(a, _z(gegenrohr)), False
    if w >= 80:
        raise ValueError("Gehrung: Winkel unter 80° eingeben (0° = gerader Schnitt).")
    t = math.tan(math.radians(w))
    return schraeg(profil, t, 0.0) if achse != ACHSEN[1] else schraeg(profil, 0.0, t)


GESCHLOSSEN_3D = ("Rundrohr", "Quadratrohr", "Rechteckrohr", rp_profile.FORM)   # 3D-Ende neu rechenbar


def _hoehe(f, x, y):
    """Höhe z einer Fläche der Messung über dem Punkt (x, y) des Querschnitts oder None (außerhalb des Zylinders).
    Ebene ['E', gx, gy, c]: z = c + gx·x + gy·y; Zylinder quer zur Rohrachse ['Z', ux, uy, ax, ay, az, r, vz]:
    z = az + vz·√(r² − s²), s = Abstand von der Zylinderachse in der Querschnittsebene."""
    if f[0] == "E":
        return f[3] + f[1] * x + f[2] * y
    _, ux, uy, ax, ay, az, r, vz = f
    s = -(x - ax) * uy + (y - ay) * ux
    if abs(s) > r:
        return None
    return az + vz * math.sqrt(r * r - s * s)


def ende_3d(profil, flaechen, huelle, schritt=0.5):
    """Schnittlänge eines 3D-Endes (mehrere Ebenen, Zylinder; aus der STEP-Messung, Felder flaechen und huelle) am
    Profil profil: die Außenkontur des Querschnitts (skizze.Querschnitt, Blick von Ende A: u = −x, v = y der Messung)
    wird fein unterteilt, jeder Punkt bekommt die Höhe der Schnittfläche (Hülle 'min' bzw. 'max' über alle Flächen),
    und die gerade Schnittlänge des Profils wird im Verhältnis Länge der Raumkurve / Länge der Kontur gestreckt;
    bei Eckradien (endkontur._mit_eckradius) liegen die Punkte auf der gerundeten Kontur und die Mehrlänge der
    Raumkurve kommt zur geraden Schnittlänge hinzu (AA-02).
    Nur geschlossene Profile (GESCHLOSSEN_3D); None, wenn das nicht geht (Fläche über einem Punkt nicht definiert)."""
    from . import skizze as sk
    if profil.get("form") not in GESCHLOSSEN_3D or not flaechen or huelle not in ("min", "max"):
        return None
    try:
        qs = sk.Querschnitt(profil)
        um = qs.umriss[0]
    except (ValueError, TypeError, ZeroDivisionError, IndexError):
        return None
    wahl = min if huelle == "min" else max
    pts = []
    for (u0, v0), (u1, v1) in zip(um, um[1:] + um[:1]):
        n = max(1, int(math.hypot(u1 - u0, v1 - v0) / schritt))
        pts += [(u0 + (u1 - u0) * i / n, v0 + (v1 - v0) * i / n) for i in range(n)]
    from . import endkontur
    rund = endkontur._mit_eckradius(qs)
    if rund:        # Punkte auf der gerundeten Außenkontur wie STEP und 3D (AA-02, Algorithmus-Audit 11.12.2026)
        pts = [sk.rund_ort(qs, u, v)[:2] for u, v in pts]
    hoehen = []
    for u, v in pts:
        z = [h for h in (_hoehe(f, -u, v) for f in flaechen) if h is not None]
        if not z:
            return None
        hoehen.append(wahl(z))
    eben = raum = 0.0
    for i, (u, v) in enumerate(pts):
        u1, v1 = pts[(i + 1) % len(pts)]
        d = math.hypot(u1 - u, v1 - v)
        eben += d
        raum += math.sqrt(d * d + (hoehen[(i + 1) % len(pts)] - hoehen[i]) ** 2)
    gerade = ende(profil)[0]
    if eben <= 0 or gerade <= 0:
        return None
    if rund:        # gerade Schnittlänge + Mehrlänge auf dem gerundeten Mantel (nicht gestreckt, sonst zu kurz)
        return gerade + raum - eben
    return gerade * raum / eben


def messprofil_text(form, a, b, wand):
    """Kennung des gemessenen Querschnitts (Form, Maße, Wand) für ein Ende aus dem STEP-Import: daran erkennt der
    Rechner, dass das Profil der Position ein anderes ist als gemessen (anderes_profil)."""
    def f(x):
        try:
            return float(x or 0)
        except (TypeError, ValueError):
            return 0.0
    return f"{form}|{f(a):.2f}|{f(b):.2f}|{f(wand):.2f}"


def _masse(form, a, b):
    a, b = _z(a), _z(b)
    return (a,) if form == "Flachstahl" else (max(a, b or a), min(a, b or a))


def anderes_profil(e, profil):
    """Gilt die gemessene Länge des Endes e für das Profil profil nicht (mehr)? Ja, wenn das Ende auf einem anderen
    Querschnitt gemessen wurde (messprofil: Form, Maße ±0,3 mm, Wand ±0,15 mm) und beim RP-Profil immer (die Messung
    zählt den Anschlag doppelt)."""
    if profil.get("form") == rp_profile.FORM and rp_profile.daten(profil.get("profil_id")):
        return True
    try:
        form, a, b, wand = str(e.get("messprofil") or "").split("|")
        a, b, wand = float(a), float(b), float(wand)
    except ValueError:
        return False
    if form != profil.get("form") or abs(wand - _z(profil.get("wand"))) > 0.15:
        return True
    return any(abs(x - y) > 0.3 for x, y in zip(_masse(form, a, b), _masse(form, profil.get("a"), profil.get("b"))))


def ende_neu(profil, e):
    """Schnittlänge eines gemessenen Endes e (Eingaben des Rechners aus dem STEP-Import) für das Profil profil neu
    gerechnet (Patrick 22.10.2026: Profil im Import geändert): gerade = Schnittlänge des Profils, Gehrung und
    Schrägschnitt zweiachsig exakt mit Winkel und Achse, 3D-Ende aus den Flächen der Messung (ende_3d).
    Ergebnis (mm, Art) oder None, wenn es nicht geht (komplexes Ende ohne Flächen, offenes Profil)."""
    form = e.get("form")
    if form == "gerade":
        return ende(profil)[0], "gerade"
    if e.get("flaechen"):
        lg = ende_3d(profil, e["flaechen"], e.get("huelle"))
        return (lg, "3D") if lg else None
    if isinstance(e.get("gegen"), dict) and _z(e["gegen"].get("d")):      # Rohranschluss: Gegenrohr neu gerechnet
        try:
            return ende(profil, gegen=e["gegen"])[0], form
        except ValueError:
            return None
    if form in ("Gehrung", "Schrägschnitt zweiachsig") and _z(e.get("winkel")):
        try:
            return ende(profil, e.get("winkel"), e.get("achse") or ACHSEN[0], None,
                        (e.get("winkel_h"), e.get("winkel_b")))[0], form
        except ValueError:
            return None
    return None


GESCHLOSSEN = ("Rundrohr", "Quadratrohr", "Rechteckrohr")
FORMEL_ARTEN = (BOHRUNG, SENKUNG, FLOWDRILL, LANGLOCH, RECHTECK, SCHLITZ, AUSKLINKUNG, POLYGON)


def _messprofil(text):
    """messprofil_text -> Profil-dict (form, a, b, wand) oder None."""
    try:
        form, a, b, wand = str(text or "").split("|")
        return dict(form=form, a=float(a), b=float(b) or None, wand=float(wand))
    except ValueError:
        return None


def anderer_querschnitt(e, profil):
    """Wurde die Kontur e auf einem anderen Querschnitt gemessen als profil (Form, Maße ±0,3 mm, Wand ±0,15 mm)?"""
    alt = _messprofil(e.get("messprofil"))
    if not alt:
        return False
    if alt["form"] != profil.get("form") or abs(alt["wand"] - _z(profil.get("wand"))) > 0.15:
        return True
    return any(abs(x - y) > 0.3 for x, y in zip(_masse(alt["form"], alt["a"], alt["b"]),
                                                _masse(alt["form"], profil.get("a"), profil.get("b"))))


def _umfang_t(qs, s):
    """Stelle s der Abwicklung -> Flächenkoordinate t (Fläche + Anteil, 0 … 4): Rundrohr in Vierteln ab 315°, wie
    die Kastenprofile ab der linken Kante der Breitseite oben."""
    s %= qs.umfang
    if qs.r:
        return 4 * s / qs.umfang
    for i, f in enumerate(qs.flaechen):
        if s < f.breite or i == len(qs.flaechen) - 1:
            return i + min(max(s, 0.0), f.breite) / f.breite
        s -= f.breite
    return 0.0


def _umfang_s(qs, t):
    if qs.r:
        return t / 4 * qs.umfang
    i = min(int(t), len(qs.flaechen) - 1)
    return sum(f.breite for f in qs.flaechen[:i]) + (t - i) * qs.flaechen[i].breite


def _umriss_neu(e, alt, profil):
    """Echten Umriss einer Kontur (Sonderkontur, Gravur) vom gemessenen Querschnitt alt auf profil übertragen
    (Patrick 23.10.2026, 3b): jeder Punkt behält Fläche und Anteil der Fläche (Kante bleibt Kante), längs bleibt
    gleich. Ergebnis (umriss [[dx, ds]], Faktor Länge, Faktor Hüllmaß, seite, q) oder None (offenes Profil)."""
    from . import skizze as sk
    if alt["form"] not in GESCHLOSSEN or profil.get("form") not in GESCHLOSSEN:
        return None
    q0, q1 = sk.Querschnitt(alt), sk.Querschnitt(profil)
    if q0.umfang <= 0 or q1.umfang <= 0:
        return None
    roh = [(float(x), float(y)) for x, y in e["umriss"]]
    pts = sk._dicht(roh)
    offen = bool(e.get("muendung"))        # Teil eines Endes: Umriss zur Mündung hin offen, keine Schließkante
    if offen:
        pts = pts[:len(pts) - pts[::-1].index(roh[-1])]
    s0 = sk.s_lage(q0, e)
    m1 = _umfang_s(q1, _umfang_t(q0, s0))
    neu, vor_alt, vor_neu = [], 0.0, 0.0
    for dx, ds in pts:
        d1 = _umfang_s(q1, _umfang_t(q0, s0 + ds)) - m1
        soll = vor_neu + (ds - vor_alt) * q1.umfang / q0.umfang       # über den Anfang der Abwicklung: stetig
        d1 += q1.umfang * round((soll - d1) / q1.umfang)
        neu.append((dx, d1))
        vor_alt, vor_neu = ds, d1

    def umfang(p):
        return sum(math.dist(p[i], p[(i + 1) % len(p)]) for i in range(len(p) - offen))

    def ausdehnung(p):
        return max(max(x for x, _ in p) - min(x for x, _ in p), max(y for _, y in p) - min(y for _, y in p))
    if umfang(pts) <= 0 or ausdehnung(pts) <= 0:
        return None
    seite, q = sk.s_zu_seite(q1, m1)
    return ([[round(x, 2), round(y, 2)] for x, y in neu], umfang(neu) / umfang(pts),
            ausdehnung(neu) / ausdehnung(pts), seite, q)


def kontur_umstellen(e, profil):
    """Kontur e aus dem STEP-Import für ein anderes Profil als gemessen (Profil von Hand geändert, Patrick 23.10.2026):
    Formel-Konturen (Bohrung, Langloch, Rechteck …) rechnen mit ihren Maßen neu (gemessene Länge fällt weg),
    Sonderkontur und Gravur mit echtem Umriss werden auf den neuen Querschnitt übertragen (_umriss_neu). Was nicht
    geht (sonstige Kontur, offenes Profil), behält die gemessene Länge und bleibt zum Prüfen markiert.
    Ergebnis (Kontur, (alt, neu) Länge je Stück oder None)."""
    if not e.get("messprofil") or not anderer_querschnitt(e, profil):
        return e, None
    art = e.get("art")
    neu_text = messprofil_text(profil.get("form"), profil.get("a"), profil.get("b"), profil.get("wand"))
    if art in FORMEL_ARTEN and _z(e.get("gemessen")) > 0:
        alt = _z(e["gemessen"])
        z = {k_: v for k_, v in e.items() if k_ not in ("gemessen", "huelle_gemessen", "dicke")}
        z["messprofil"] = neu_text
        try:
            lg = kontur(z)[0]
        except ValueError:
            return e, None
        if profil.get("form") == "Rundrohr" and art in (BOHRUNG, SENKUNG) and not z.get("d3"):
            lg = dreid.bohrung_2d_rundrohr(_z(z.get("d")), profil.get("a"), profil.get("wand")) or lg
        return z, (alt, lg)
    if art in MIT_UMRISS and e.get("umriss"):
        um = _umriss_neu(e, _messprofil(e["messprofil"]), profil)
        if um is None:
            return e, None
        punkte_, f_lg, f_h, seite, q = um
        alt = _z(e.get("gemessen")) or _z(e.get("laenge"))
        z = {k_: v for k_, v in e.items() if k_ not in ("gemessen", "huelle_gemessen", "seite", "q", "dicke")}
        z.update(umriss=punkte_, laenge=round(alt * f_lg, 1), messprofil=neu_text)
        h = _z(e.get("huelle_gemessen")) or _z(e.get("huelle"))
        if h:
            z["huelle"] = round(h * f_h, 1)
        if seite is not None and seite != "oben":
            z["seite"] = seite
        if abs(q) > 0.05:
            z["q"] = q
        if e.get("muendung"):            # offene Stelle am Ende: wie der Umriss Fläche und Anteil behalten
            from . import skizze as sk
            q0, q1 = sk.Querschnitt(_messprofil(e["messprofil"])), sk.Querschnitt(profil)
            z["muendung"] = [round(_umfang_s(q1, _umfang_t(q0, _z(s_))), 2) for s_ in e["muendung"]]
        return z, (alt, z["laenge"])
    return e, None


def konturen_umstellen(eingaben, profil):
    """Alle Konturen der Eingaben für profil (kontur_umstellen). Ergebnis (Eingaben, Hinweise, Differenz Schneidweg,
    Differenz Gravur) in mm je Teil; Hinweise 'Schneidweg alt → neu' und was gemessen bleibt."""
    from .rechnen import zahl
    if not eingaben:
        return eingaben, [], 0.0, 0.0
    konturen, d_schnitt, d_gravur, neu_n, alt_sum, neu_sum, bleibt = [], 0.0, 0.0, 0, 0.0, 0.0, 0
    for e in eingaben.get("konturen") or ():
        z, lg = kontur_umstellen(e, profil)
        konturen.append(z)
        n = int(_z(e.get("anzahl")) or 1)
        if lg:
            neu_n += 1
            if e.get("art") == GRAVUR:
                d_gravur += n * (lg[1] - lg[0])
            elif e.get("art") != FLOWDRILL:
                d_schnitt += n * (lg[1] - lg[0])
                alt_sum += n * lg[0]
                neu_sum += n * lg[1]
        elif e.get("messprofil") and anderer_querschnitt(e, profil):
            bleibt += 1
    hinweise = []
    if neu_n:
        hinweise.append(f"{neu_n} Kontur{'en' if neu_n > 1 else ''} für Profil {profil.get('profil_id') or ''} neu "
                        f"gerechnet: Schneidweg {zahl(alt_sum, 1)} → {zahl(neu_sum, 1)} mm".replace("  ", " ")
                        + (f", Gravur {'+' if d_gravur > 0 else '−'}{zahl(abs(d_gravur), 1)} mm"
                           if abs(d_gravur) >= 0.05 else ""))
    if bleibt:
        hinweise.append(f"{bleibt} Kontur{'en' if bleibt > 1 else ''} nicht umrechenbar (gemessen an einem anderen "
                        "Querschnitt): gemessene Länge übernommen, bitte prüfen")
    return dict(eingaben, konturen=konturen), hinweise, d_schnitt, d_gravur


STEG = 2.0      # mm, Steg an den Enden eines Teils aus größerem Profil bzw. Ring aus dem Rohr (Patrick 25.10.2026)
OFFEN_SCHENKEL = ("L-Profil", "U-Profil", "C-Profil")


def messprofil_eingaben(eingaben):
    """Gemessener Querschnitt der Eingaben (messprofil an Ende A bzw. B aus dem STEP-Import) als dict oder None."""
    for s in ("a", "b"):
        mp = _messprofil(((eingaben or {}).get(s) or {}).get("messprofil"))
        if mp:
            return mp
    return None


def schenkel_kuerzen(mess, profil, laenge):
    """Winkel, U oder C aus einem größeren Profil (Patrick 25.10.2026: „Winkel 33x30x6 gab es nur als 60x40x6“).
    mess = gemessener Querschnitt (form, a, b, wand), profil = Profil der Position, laenge = Teilelänge [mm].
    Gleiche Form, größer: die Schenkel werden gekürzt, an den Enden bleibt je ein Steg STEG mm stehen – je gekürztem
    Schenkel ein Längsschnitt zwischen den Stegen und zwei Querschnitte um die Stege (Breite, um die er kürzer wird).
    U/C nur bei gleicher Steghöhe. Rohr statt des offenen Profils: je ein Ring STEG mm an den Enden, dazwischen
    alles ausgeschnitten, was nicht zum Profil gehört – zwei Längsschnitte + je Ring der freie Umfang.
    Ergebnis dict(schnitte=[Länge je Schnitt], schnitt=Summe, text) bzw. dict(schnitte=[], schnitt=0, text=Hinweis)
    oder None (nichts zu kürzen)."""
    from .rechnen import zahl
    if not mess or not profil or mess.get("form") not in OFFEN_SCHENKEL:
        return None
    gemessen, laenge = mess["form"], _z(laenge)
    a, b, pa, pb = _z(mess.get("a")), _z(mess.get("b")), _z(profil.get("a")), _z(profil.get("b"))
    pid = profil.get("profil_id") or ""
    if laenge <= 4 * STEG:
        return None
    if profil.get("form") == gemessen:
        if gemessen == "L-Profil":
            if (pa >= pb) != (a >= b):
                pa, pb = pb, pa
            kuerzer = [pa - a, pb - b]
        else:                   # U/C: Steg (a) bleibt, beide Schenkel (b) kürzer
            if abs(pa - a) > 0.3:
                return dict(schnitte=[], schnitt=0.0,
                            text=f"{gemessen} aus {pid}: Steghöhe anders, Schneidweg bitte prüfen".replace("  ", " "))
            kuerzer = [pb - b, pb - b]
        if any(x < -0.3 for x in (pa - a, pb - b)):
            return None
        kuerzer = [x for x in kuerzer if x > 0.3]
        if not kuerzer:
            return None
        schnitte = [laenge - 2 * STEG + 2 * x for x in kuerzer]
        return dict(schnitte=schnitte, schnitt=sum(schnitte),
                    text=(f"{gemessen} aus {pid}: {len(kuerzer)} Schenkel gekürzt, je ein Steg {zahl(STEG, 0)} mm "
                          f"an den Enden (Schnitt {zahl(sum(schnitte), 1)} mm)").replace("  ", " "))
    if profil.get("form") in ("Quadratrohr", "Rechteckrohr", "Rundrohr"):
        u_rohr = opt.schnittlaenge(profil["form"], pa, pb or pa, profil.get("wand"))
        belegt = opt.schnittlaenge(gemessen, a, b, mess.get("wand"))
        if u_rohr <= 0:
            return None
        schnitte = [laenge - 2 * STEG] * 2 + [max(u_rohr - belegt, 0.0)] * 2
        return dict(schnitte=schnitte, schnitt=sum(schnitte),
                    text=(f"{gemessen} aus dem Rohr {pid}: je ein Ring {zahl(STEG, 0)} mm an den Enden, dazwischen "
                          f"ausgeschnitten (Fenster {zahl(sum(schnitte), 1)} mm)").replace("  ", " "))
    return None


def richtung_pruefen(profil, richtung, achse):
    """Passt die Richtung (am längsten …) zur Gehrungsachse? Beim Rechteckrohr liegt die Breitseite oben: 0°/180°
    kippt über die kürzere Seite, 90°/270° über die längere. Ergebnis: Fehlertext oder None."""
    from .rechnen import zahl
    form, a, b = profil.get("form"), _z(profil.get("a")), _z(profil.get("b")) or _z(profil.get("a"))
    if form != "Rechteckrohr" or abs(a - b) < 1e-9 or richtung % 90:
        return None
    quer = a if achse != ACHSEN[1] else b            # Maß, über das die Gehrung läuft
    soll = min(a, b) if richtung % 180 == 0 else max(a, b)
    if abs(quer - soll) > 1e-9:
        return (f"Richtung {int(richtung)}° passt nicht zur Gehrung {achse} (Breitseite oben: 0°/180° über "
                f"{zahl(min(a, b), 1)} mm, 90°/270° über {zahl(max(a, b), 1)} mm)")
    return None


def punkte_roh(text):
    """'0,0; 40,0; 40,20,0.4142' -> [(0, 0, 0), (40, 0, 0), (40, 20, 0.4142)]: Eckpunkte mit Bogen zum nächsten
    Punkt (dritte Zahl = Bulge wie in DXF: tan(Öffnungswinkel/4), + = gegen den Uhrzeiger, 0/leer = Gerade; DXF-Import
    3E-9). Komma oder Leerzeichen zwischen den Zahlen."""
    out = []
    for teil in str(text or "").split(";"):
        z = teil.replace(",", " ").split()
        if not z:
            continue
        if len(z) not in (2, 3):
            raise ValueError(f"Polygon: Punkt '{teil.strip()}' als x,y eingeben.")
        try:
            out.append((float(z[0]), float(z[1]), float(z[2]) if len(z) == 3 else 0.0))
        except ValueError:
            raise ValueError(f"Polygon: Punkt '{teil.strip()}' ist keine Zahl.")
    return out


BOGEN_SEHNE = 0.02      # mm: größter Abstand Sehne–Bogen, wenn Bögen für Länge, Fläche und Bild in Punkte zerfallen


def bogen_punkte(p, q, bulge, sehne=BOGEN_SEHNE):
    """Punkte des Bogens von p nach q (ohne p, mit q) für einen Bulge; Gerade: [q]."""
    if abs(bulge) < 1e-12:
        return [q]
    c = math.dist(p, q)
    if c < 1e-12:
        return [q]
    th = 4 * math.atan(bulge)                       # Öffnungswinkel mit Vorzeichen
    r = c / (2 * math.sin(abs(th) / 2))
    mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
    d = r * math.cos(th / 2)                        # Abstand Sehnenmitte–Mittelpunkt (vorzeichenrichtig über th)
    nx, ny = -(q[1] - p[1]) / c, (q[0] - p[0]) / c  # links von p->q
    s = 1 if th > 0 else -1
    cx, cy = mx + nx * d * s, my + ny * d * s
    a0 = math.atan2(p[1] - cy, p[0] - cx)
    schritt = 2 * math.acos(max(-1.0, 1 - sehne / r)) if r > sehne else math.pi / 2
    n = max(2, min(720, math.ceil(abs(th) / max(min(schritt, math.radians(5)), 1e-6))))
    return [(cx + r * math.cos(a0 + th * k / n), cy + r * math.sin(a0 + th * k / n)) for k in range(1, n)] + [q]


def punkte(text):
    """'0,0; 40,0; 40,20' -> [(0, 0), (40, 0), (40, 20)] (Komma oder Leerzeichen zwischen x und y); Bögen (dritte
    Zahl, siehe punkte_roh) als Punkte mit höchstens BOGEN_SEHNE Abweichung."""
    roh = punkte_roh(text)
    if not any(b for *_, b in roh):
        return [(x, y) for x, y, _ in roh]
    out = []
    for i, (x, y, b) in enumerate(roh):
        out.append((x, y))
        if b:
            q = roh[(i + 1) % len(roh)]
            out += bogen_punkte((x, y), (q[0], q[1]), b)[:-1]
    return out


# Gesamtprüfung 25.11.2026 (Befund G-02): eine Konturzeile mit einer vertippten Anzahl (z. B. 10.000.000 statt 10)
# bzw. Reihen eines Lochfelds legte je Kontur einen Listeneintrag an, bis der Arbeitsspeicher voll war (Programm
# hängt bzw. stürzt ab). So viele Konturen hat kein Rohrteil: die Zeile meldet dann einen Fehler wie fehlende Maße.
KONTUREN_MAX = 100000       # Konturen je Zeile der Konturtabelle (Anzahl × Reihen bzw. Löcher × Kopien am Umfang)


def kontur(e):
    """Eine Zeile der Konturtabelle: (Schnittlänge je Stück, Hüllmaß oder None = groß, Anzahl). ValueError bei
    fehlenden oder unmöglichen Maßen."""
    for wert in e.values():         # G-06: auch Eingabemaße (z. B. Senk-Ø), die _kontur nicht selbst prüft
        if isinstance(wert, float) and not math.isfinite(wert):
            raise ValueError(f"{e.get('art')}: Maß ist keine gültige Zahl – Kontur prüfen.")
    lg, hk, n = _kontur(e)
    if n * (1 + len(e.get("kopien") or ())) > KONTUREN_MAX:
        raise ValueError(f"{e.get('art')}: {n * (1 + len(e.get('kopien') or ())):,} Konturen in einer Zeile – "
                         f"Anzahl bzw. Reihen prüfen (höchstens {KONTUREN_MAX:,}).".replace(",", "."))
    # Gesamtprüfung G-06: ein ungültiger Zahlenwert (NaN/unendlich, z. B. aus einer kaputten Importdatei) ergab einen
    # NaN-Schneidweg, der still in Zeit und Preis lief; jetzt eine Meldung je Zeile wie bei fehlenden Maßen
    if not math.isfinite(lg) or (hk is not None and not math.isfinite(hk)):
        raise ValueError(f"{e.get('art')}: Maß ist keine gültige Zahl – Kontur prüfen.")
    return lg, hk, n


def _kontur(e):
    art, n = e.get("art"), int(_z(e.get("anzahl")) or 0)
    if n < 1:
        raise ValueError(f"{art}: Anzahl fehlt.")
    if _z(e.get("gemessen")) > 0:       # aus der STEP-Messung, Maße unverändert: gemessene Länge
        lg, hk, _ = _kontur(dict(e, gemessen=None, laenge=e.get("laenge") or e["gemessen"]))
        return _z(e["gemessen"]), (_z(e.get("huelle_gemessen")) or hk), n
    if art == BOHRUNG:
        d = _z(e.get("d"))
        if d <= 0:
            raise ValueError("Bohrung: Ø fehlt.")
        return math.pi * d, d, n
    if art == FLOWDRILL:                # der Laser markiert nur (Bohrungen prüfen: Gravur oder Loch Ø 0,5)
        d = _z(e.get("d"))
        if d <= 0:
            raise ValueError("Flowdrill: Kernloch Ø fehlt.")
        return 0.0, d, n
    if art == SENKUNG:
        d, D = _z(e.get("d")), _z(e.get("D"))
        if d <= 0:
            raise ValueError("Senkung: Bohrung Ø fehlt.")
        if D and D <= d:
            raise ValueError("Senkung: Senk-Ø muss größer als die Bohrung sein.")
        return math.pi * d, d, n
    if art == AUSKLINKUNG:
        l_, b_, r, f = _z(e.get("l")), _z(e.get("b")), _z(e.get("r")), _z(e.get("fase"))
        if f:                           # zwei Ecken innen gefast: je Ecke f √2 statt 2 f
            if l_ <= 0 or b_ <= 0 or 2 * f > b_ or f > l_:
                raise ValueError("Ausklinkung: Länge und Breite > 0, Fase höchstens halbe Breite.")
            return 2 * (l_ - f) + (b_ - 2 * f) + 2 * math.sqrt(2) * f, max(l_, b_), n
        if l_ <= 0 or b_ <= 0 or 2 * r > b_ or r > l_:
            raise ValueError("Ausklinkung: Länge und Breite > 0, Eckradius höchstens halbe Breite.")
        return 2 * (l_ - r) + (b_ - 2 * r) + math.pi * r, max(l_, b_), n
    if art == LANGLOCH:
        l_, b_ = _z(e.get("l")), _z(e.get("b"))
        if b_ <= 0 or l_ < b_:
            raise ValueError("Langloch: Länge ≥ Breite > 0 eingeben.")
        return 2 * (l_ - b_) + math.pi * b_, l_, n
    if art == RECHTECK:
        b_, h_, r, f = _z(e.get("b")), _z(e.get("h")), _z(e.get("r")), _z(e.get("fase"))
        if f:                           # vier Ecken gefast
            if b_ <= 0 or h_ <= 0 or 2 * f > min(b_, h_):
                raise ValueError("Rechteck: Breite und Höhe > 0, Fase höchstens halbe Seite.")
            return 2 * (b_ + h_) - 8 * f + 4 * math.sqrt(2) * f, max(b_, h_), n
        if b_ <= 0 or h_ <= 0 or 2 * r > min(b_, h_):
            raise ValueError("Rechteck: Breite und Höhe > 0, Eckradius höchstens halbe Seite.")
        return 2 * (b_ + h_) - 8 * r + 2 * math.pi * r, max(b_, h_), n
    if art == SCHLITZ:
        l_, b_ = _z(e.get("l")), _z(e.get("b"))
        if l_ <= 0 or b_ <= 0:
            raise ValueError("Schlitz: Tiefe und Breite > 0 eingeben.")
        return 2 * l_ + b_, max(l_, b_), n
    if art == LOCHFELD:
        d, l_, reihen = _z(e.get("d")), _z(e.get("lang")), _z(e.get("reihen")) or 1
        if d <= 0:
            raise ValueError("Lochfeld: Ø fehlt.")
        if reihen < 1 or reihen != int(reihen):
            raise ValueError("Lochfeld: Reihen quer als ganze Zahl ab 1 eingeben.")
        if reihen > 1 and _z(e.get("teilung_q")) <= 0:
            raise ValueError("Lochfeld: Teilung quer fehlt (mehrere Reihen).")
        if n > 1 and _z(e.get("abstand")) <= 0 and e.get("x") is not None:
            raise ValueError("Lochfeld: Teilung längs (Spalte Abstand) fehlt.")
        if l_ and l_ < d:
            raise ValueError("Lochfeld: Langloch-Länge mindestens so groß wie die Breite.")
        lg = 2 * (l_ - d) + math.pi * d if l_ > d else math.pi * d
        if e.get("muster") in ("Lochkreis", "Spirale"):     # Plan Paket 7
            k = _z(e.get("lk_n"))
            if k < 1 or k != int(k):
                raise ValueError(f"{e['muster']}: Anzahl Löcher als ganze Zahl ab 1 eingeben.")
            if e["muster"] == "Lochkreis" and (_z(e.get("lk_d")) <= d or k < 2 and _z(e.get("lk_d")) <= 0):
                raise ValueError("Lochkreis: Teilkreis-Ø größer als der Loch-Ø eingeben.")
            if e["muster"] == "Lochkreis" and k > 1 and math.pi * _z(e.get("lk_d")) / k <= max(d, l_):
                raise ValueError("Lochkreis: die Löcher berühren sich (Teilkreis größer oder weniger Löcher).")
            if e["muster"] == "Spirale" and (_z(e.get("sp_winkel")) <= 0 or _z(e.get("sp_steigung")) < 0):
                raise ValueError("Spirale: Winkel je Loch (> 0) und Steigung je Umdrehung eingeben.")
            return lg, max(d, l_), n * int(k)
        return lg, max(d, l_), n * int(reihen)
    if art == DURCHBRUCH:               # Länge und Umriss aus dem Profil (durchbruch_ergaenzen)
        lg = _z(e.get("laenge_dd"))
        if lg <= 0:
            raise ValueError(e.get("fehler_dd") or "Durchbruch: Gegenrohr Ø bzw. Breite eingeben (nur bei Rund-, "
                                                   "Quadrat- und Rechteckrohr).")
        return lg, _z(e.get("huelle_dd")) or None, n
    if art == AUSSCHNITT:               # Länge und Umriss aus dem Profil (ausschnitt_ergaenzen)
        lg = _z(e.get("laenge_as"))
        if lg <= 0:
            if e.get("fehler_as"):
                raise ValueError(e["fehler_as"])
            from . import ausschnitt
            pk = ausschnitt.kontur_punkte(e)    # ohne Profil: Umfang der Kontur selbst (meldet fehlende Maße)
            if _z(e.get("tiefe")) <= 0:
                raise ValueError("Ausschnitt mit Tiefe: Tiefe (Maß 3) eingeben.")
            return (sum(math.dist(pk[i], pk[(i + 1) % len(pk)]) for i in range(len(pk))),
                    max(max(x for x, _ in pk) - min(x for x, _ in pk), max(y for _, y in pk) - min(y for _, y in pk)),
                    n)
        return lg, _z(e.get("huelle_as")) or None, n
    if art == POLYGON:
        pk = punkte(e.get("punkte"))
        if len(pk) < 3:
            raise ValueError("Polygon: mindestens 3 Eckpunkte x,y eingeben.")
        lg = sum(math.dist(pk[i], pk[(i + 1) % len(pk)]) for i in range(len(pk)))
        return lg, max(max(x for x, _ in pk) - min(x for x, _ in pk), max(y for _, y in pk) - min(y for _, y in pk)), n
    if art in (SONSTIGE, SONDERKONTUR):
        lg = _z(e.get("laenge"))
        if lg <= 0:
            raise ValueError(f"{'Sonstige Kontur' if art == SONSTIGE else art}: Schnittlänge fehlt.")
        return lg, (_z(e.get("huelle")) or None), n
    if art == GRAVUR:
        lg = _z(e.get("laenge"))
        if lg <= 0:
            raise ValueError("Gravur: Gravurlänge fehlt.")
        return lg, None, n
    if art == TEXT_GRAVUR:
        from . import gravur_text
        if _z(e.get("hoehe")) <= 0 or not str(e.get("text") or "").strip():
            raise ValueError("Text-Gravur: Text und Schrifthöhe eingeben.")
        return gravur_text.laenge(e["text"], _z(e["hoehe"])), None, n
    if art == V_AUSSCHNITT:
        from . import knickrahmen
        return (*knickrahmen.kontur(e), n)
    raise ValueError(f"Unbekannte Konturart '{art}'.")


def rechnen(eingaben, profil, grenzen, gewinde=None, maschine=None, laenge=None):
    """Schneidweg je Teil aus den Eingaben. profil = Stammdaten-Zeile, grenzen = Regel der Konturklassen
    (rechnen.kontur_regel: Grenzen der Maschine, mit Wandstärke auch die Faktoren × Wand). maschine = Stammdaten-
    Zeile der Maschine für die Grenzen des Schwenkwinkels (3D, dreid; None = Vorgabe ±45°): mit Häkchen
    'd3' der Eingaben wird eine Bohrung in 3D als Ellipse auf der Wand gerechnet (Länge und Hüllmaß mit dem
    begrenzten Winkel), eine Gehrung in 3D behält ihre Länge (nur der Kopf ist geschwenkt).
    Ergebnis dict(schritte=[{text, anzahl, laenge_stueck, laenge, einstiche, huelle, klasse, schaetzung}],
    felder={Feldname der Position: Wert}, schneidweg, einstiche, schaetzung, fehler=[Texte]).
    gewinde = [(Gewinde, Kernloch-Ø)] aus den Stammdaten für den Gewinde-Vorschlag (leer: übliche Kernlöcher).
    laenge = Teilelänge der Position (leer: gemessene Länge l_step): Winkel/U/C aus einem größeren Profil bzw. dem
    Rohr (schenkel_kuerzen) bekommen die Längsschnitte zwischen den Stegen als eigene Zeile."""
    from . import knickrahmen as kn, steckverbindung as sv
    from .rechnen import einstiche_ende, grenzen_text, kontur_klasse, konturen_text, konturklassen, zahl
    profil = mit_radius(profil, eingaben)
    schritte, fehler, liste, enden, gehrung, richtung_fehlt = [], [], [], [], {}, []
    richtung_fehlt_text = []
    hinweise_3d, hinweise_ende = [], []
    gravur_zeilen = 0.0
    mit_3d = eingaben.get("d3") is True
    form = profil.get("form")
    hk_ende = max(_z(profil.get("a")), _z(profil.get("b")))
    n_ende = einstiche_ende(form)
    nasen_plus = 0.0
    for seite, titel in (("a", "Anfangsschnitt"), ("b", "Endschnitt")):
        e = eingaben.get(seite) or {}
        zwei = e.get("achse") == ACHSE_ZWEI
        kipp = (e.get("winkel_h"), e.get("winkel_b")) if zwei else None
        try:
            lg, sch = ende(profil, e.get("winkel"), e.get("achse") or ACHSEN[0], e.get("sattel"), kipp,
                           e.get("gegen"))
            sat = _z(e.get("sattel"))
            gg = e.get("gegen") if isinstance(e.get("gegen"), dict) and _z(e["gegen"].get("d")) else None
        except ValueError as f:
            fehler.append(f"{titel}: {f}")
            lg, sch = ende(profil)
            sat, gg = 0, None
        w = gesamtwinkel(*kipp) if zwei else abs(_z(e.get("winkel")))
        if zwei:
            text = (f"{titel} Schrägschnitt {zahl(abs(_z(kipp[0])), 1)}° über Höhe und {zahl(abs(_z(kipp[1])), 1)}° "
                    f"über Breite (gesamt {zahl(w, 1)}°)" if w else f"{titel} gerade")
        else:
            text = titel + (f" auf Gegenrohr {gegen_text(gg)}" if gg else
                            f" Ausklinkung auf Rundrohr Ø {zahl(sat, 1)}" if sat else
                            f" Gehrung {zahl(w, 1)}°" + (f" {e.get('achse') or ACHSEN[0]}" if form != "Rundrohr"
                                                          else "") if w else " gerade")
        gerade = not w and not sat and not gg
        kt = None if (w or sat or gg) else _endkontur(e)
        if kt:                              # Endkontur (endkontur.py): V, U, S, Bogen, Stufen, Freiform …
            from . import endkontur, skizze as sk_
            qs_ = sk_.Querschnitt(profil)
            lg, sch, gerade = endkontur.schnittlaenge(qs_, kt, lg), False, False
            text = f"{titel} Endkontur {endkontur.text(kt)}"
            for art_, txt_, _s0, _s1 in endkontur.pruefen(qs_, kt, _z((maschine or {}).get("schnittverlust")) or 0.2,
                                                          laenge, profil.get("wand")):
                (fehler if art_ == endkontur.FEHLER else hinweise_ende).append(f"{titel}: {txt_}")
        sat = sat or bool(gg)               # Gegenrohr wie Ausklinkung: keine Gehrungsrichtung, kein 3D-Kopf
        if _z(e.get("gemessen")) > 0 and not kt:    # aus der STEP-Messung: gemessene Länge und Form
            neu = ende_neu(profil, e) if anderes_profil(e, profil) else None
            text = f"{titel} {e.get('form') or ''}".rstrip() + (f" {zahl(w, 1)}°" if w else "")
            if neu:             # anderes Profil als gemessen (oder RP): mit der gemessenen Form neu gerechnet
                lg, sch, gerade = neu[0], False, e.get("form") == "gerade"
                text += f" (STEP-Form, für {profil.get('profil_id') or 'das Profil'} gerechnet)"
            else:
                lg, sch, gerade = _z(e["gemessen"]), False, e.get("form") == "gerade"
                text += " (STEP gemessen)"
                if anderes_profil(e, profil):
                    hinweise_ende.append(f"{titel}: gemessen an einem anderen Querschnitt "
                                         f"({str(e.get('messprofil')).split('|')[0]}), Form {e.get('form') or '?'} "
                                         "nicht neu rechenbar: gemessene Länge gilt, bitte prüfen")
        nb = sv.nasen(e)
        if nb:                          # Steckverbindung: Nasen am Ende, je Nase zwei Flanken
            lg += _z(nb.get("plus"))
            gerade = False
            text += (f", {int(_z(nb.get('anzahl')))} Nase{'n' if _z(nb.get('anzahl')) != 1 else ''} "
                     f"{zahl(_z(nb.get('bN')), 1)} × {zahl(_z(nb.get('lN')), 1)} (Steckverbindung)")
            nasen_plus += _z(nb.get("laenge_plus"))
        fase = e.get("fase") if isinstance(e.get("fase"), dict) else None
        if fase and not w and not sat:
            # Fase am Ende (Patrick 25.11.2026): durch die ganze Wand und mit 3D-Bearbeitung ein 3D-Schnitt, sonst
            # wird sie nicht gelasert (22.10.2026) und das Ende an der längsten Stelle gerade geschnitten
            fw = _z(fase.get("winkel"))
            if mit_3d and e.get("d3") and fase.get("ganze_wand") and fw:
                v, h_ = dreid.gehrung_begrenzen(fw, maschine)
                text += f", Fase {zahl(fw, 1)}° in 3D (Kopf {zahl(v, 1)}°)"
                if h_:
                    hinweise_3d.append(f"{titel}: {h_.replace('Gehrung', 'Fase')} Die Fasenfläche ist dann nicht "
                                       "maßhaltig.")
            else:
                text += ", Fase nicht gelasert"
                if fase.get("ganze_wand") and fw and not mit_3d:
                    hinweise_3d.append(f"{titel}: Fase {zahl(fw, 1)}° durch die ganze Wand – als 3D-Schnitt nur mit "
                                       "3D-Schnittbearbeitung (Häkchen am Teil); so gerechnet: nicht gelasert, Ende "
                                       "an der längsten Stelle.")
        if mit_3d and e.get("d3") and w and not sat:
            v, h_ = dreid.gehrung_begrenzen(w, maschine)
            text += f", in 3D (Kopf {zahl(v, 1)}°)"
            if h_:
                hinweise_3d.append(f"{titel}: {h_} Die Gehrungsfläche ist dann nicht maßhaltig.")
        elif mit_3d and e.get("d3") and not (fase and _z(fase.get("winkel")) and fase.get("ganze_wand")) \
                and dreid.ende_schwenk(e):
            # Ende ohne Gehrung mit schräger Schnittfläche (STEP gemessen, Patrick 30.11.2026): Kopf um den Schwenk
            v, h_ = dreid.gehrung_begrenzen(dreid.ende_schwenk(e), maschine)
            text += f", in 3D (Kopf bis {zahl(v, 1)}°, Schnittfläche wie STEP)"
            if h_:
                hinweise_3d.append(f"{titel}: {h_.replace('Gehrung in 3D', 'Ende in 3D')} Die Schnittfläche ist "
                                   "dann nicht maßhaltig.")
        schritte.append(dict(text=text, anzahl=1, laenge_stueck=lg, laenge=lg, einstiche=n_ende,
                             huelle=_z(e.get("huelle_gemessen")) or hk_ende, klasse="Ende", schaetzung=sch,
                             gerade=gerade))
        gehrung[seite] = None
        if w and not sat and e.get("richtung") is None and form in MIT_RICHTUNG and not _z(e.get("gemessen")) \
                and not zwei:
            richtung_fehlt.append(titel)
            r_ = angenommene_richtung(profil, e.get("achse"))
            richtung_fehlt_text.append(next(t for t, v in RICHTUNGEN.items() if v == r_))
        if w and not sat and e.get("richtung") is not None and form in MIT_RICHTUNG:
            f_ = None if zwei else richtung_pruefen(profil, e.get("richtung"), e.get("achse") or ACHSEN[0])
            if f_:
                fehler.append(f"{titel}: {f_}")
            else:
                gehrung[seite] = naht.ende_text(w, e["richtung"])
        enden.append(("A" if seite == "a" else "E", schritte[-1]["huelle"], lg))
    umgestellt, bleibt = 0, 0
    radius_qs = None                # Querschnitt, Mantel, Ring für Konturen am Eckradius (erst bei Bedarf)
    for e in eingaben.get("konturen") or ():
        e, lg_neu = kontur_umstellen(e, profil)        # anderes Profil als gemessen: neu bzw. übertragen
        if e.get("art") == V_AUSSCHNITT:
            try:
                e = kn.zeile_ergaenzen(e, profil)
            except ValueError as f:
                fehler.append(str(f))
                continue
        elif e.get("art") == DURCHBRUCH:
            e = durchbruch_ergaenzen(e, profil)
        elif e.get("art") == AUSSCHNITT:
            e = ausschnitt_ergaenzen(e, profil)
            hinweise_3d += [f"{AUSSCHNITT}: {h_}" for h_ in e.get("hinweis_as") or ()]
        if lg_neu:
            umgestellt += 1
        elif e.get("messprofil") and _z(e.get("gemessen")) and anderer_querschnitt(e, profil):
            bleibt += 1
        try:
            lg, hk, n = kontur(e)
        except ValueError as f:
            fehler.append(str(f))
            continue
        masse = (f"{len(punkte_roh(e.get('punkte')))} Eckpunkte" if e.get("art") == POLYGON else
                 " × ".join(zahl(_z(e.get(k_)), 2) for k_, _ in MASSE.get(e.get("art"), ()) if _z(e.get(k_))))
        if e.get("art") == LOCHFELD and e.get("muster") in ("Lochkreis", "Spirale"):
            k = int(_z(e.get("lk_n")) or 1)
            masse = ((f"Langloch {zahl(_z(e['lang']), 2)} × {zahl(_z(e['d']), 2)}" if _z(e.get("lang")) > _z(e.get("d"))
                      else f"Ø {zahl(_z(e.get('d')), 2)}")
                     + (f", Lochkreis {k} × auf Ø {zahl(_z(e.get('lk_d')), 1)}" if e["muster"] == "Lochkreis" else
                        f", Spirale {k} Löcher je {zahl(_z(e.get('sp_winkel')), 1)}°, Steigung "
                        f"{zahl(_z(e.get('sp_steigung')), 1)} mm")
                     + (f", Start {zahl(_z(e.get('lk_start')), 1)}°" if _z(e.get("lk_start")) else "")
                     + (f", {int(_z(e.get('anzahl')))} × längs, Abstand {zahl(_z(e.get('abstand')), 1)}"
                        if int(_z(e.get("anzahl")) or 1) > 1 else ""))
        elif e.get("art") == LOCHFELD:
            reihen = int(_z(e.get("reihen")) or 1)
            masse = ((f"Langloch {zahl(_z(e['lang']), 2)} × {zahl(_z(e['d']), 2)}" if _z(e.get("lang")) > _z(e.get("d"))
                      else f"Ø {zahl(_z(e.get('d')), 2)}")
                     + f", {int(_z(e.get('anzahl')))} längs × {reihen} Reihe{'n' if reihen > 1 else ''}"
                     + (f", Teilung {zahl(_z(e.get('abstand')), 1)}" if _z(e.get("abstand")) else "")
                     + (f" × {zahl(_z(e.get('teilung_q')), 1)}" if reihen > 1 else "")
                     + (", versetzt" if e.get("versetzt") and reihen > 1 else ""))
        elif e.get("art") == AUSSCHNITT:
            masse = ausschnitt_text(e)
        elif e.get("art") == DURCHBRUCH:
            masse = "für Gegenrohr " + gegen_text(dict(e, versatz=e.get("versatz") if form == "Rundrohr"
                                                       else e.get("q")))
        elif _z(e.get("fase")) and e.get("art") in MIT_FASE:
            masse += f", Ecken gefast {zahl(_z(e['fase']), 1)}"
        kopien = len(e.get("kopien") or ())
        if kopien:                      # Kopien am Umfang (beide Wände, alle Seiten …): je Lage 1 + kopien Stück
            n *= 1 + kopien
            masse += {"beide": ", beide Wände", "alle": ", alle vier Seiten"}.get(e.get("wand"),
                                                                                  f", {1 + kopien}× am Umfang")
        if _z(e.get("drehung")) and e.get("art") not in (BOHRUNG, SENKUNG, FLOWDRILL, GRAVUR):
            masse += f", gedreht {zahl(_z(e.get('drehung')), 1)}°"
        parallel = e.get("schnitt") == "parallel" and form in ("Rundrohr",) + opt.RADIUS_FORMEN \
            and e.get("art") not in GRAVUREN and e.get("art") != FLOWDRILL
        if parallel and not mit_3d:
            hinweise_3d.append(f"{e.get('art')}: Schnitt parallel zur Konturachse braucht die 3D-Schnittbearbeitung "
                               "(Häkchen am Teil); gerechnet senkrecht zur Oberfläche.")
            parallel = False
        elif parallel:
            masse += ", Schnitt parallel (3D)"
        if e.get("art") == V_AUSSCHNITT:
            masse = (f"β {zahl(_z(e.get('beta')), 1)}°, Steg {e.get('seite') or 'oben'}"
                     + (f", Freistich Ø {zahl(_z(e.get('freistich')), 1)}" if _z(e.get("freistich")) else "")
                     + (f" bei x = {zahl(_z(e.get('x')), 1)}" if e.get("x") is not None else "")
                     + (f", Innenwand schräg 3D (Kopf {zahl(_z(e.get('beta')) / 2, 1)}°)" if e.get("d3") else "")
                     + kn.schliessung_text(e))
        if form == "Rundrohr" and e.get("art") in (BOHRUNG, SENKUNG) and not _z(e.get("gemessen")) \
                and not (mit_3d and e.get("d3")) and not parallel:
            # 2D: Strahl zur Rohrmitte, außen breiter als die Konstruktion (Messung macht das schon selbst)
            lg = dreid.bohrung_2d_rundrohr(_z(e.get("d")), profil.get("a"), profil.get("wand")) or lg
        elif form == "Rundrohr" and e.get("art") in (LANGLOCH, RECHTECK, SCHLITZ, POLYGON, LOCHFELD) \
                and not _z(e.get("gemessen")) and not parallel and e.get("wand") != "beide":
            # 2D (Patrick 26.10.2026): Innenkante maßhaltig, außen am Umfang um Außen-/Innenradius breiter
            from .skizze import umriss_kontur
            ein = e
            if e.get("art") == LOCHFELD:    # je Loch: Bohrung bzw. Langloch des Felds
                d_, l_ = _z(e.get("d")), _z(e.get("lang"))
                ein = dict(art=LANGLOCH, l=l_, b=d_, quer=e.get("quer"), drehung=e.get("drehung")) if l_ > d_ \
                    else None
                if ein is None:
                    lg = dreid.bohrung_2d_rundrohr(d_, profil.get("a"), profil.get("wand")) or lg
            if ein is not None:
                lg *= dreid.umriss_2d_faktor(umriss_kontur(ein), profil.get("a"), profil.get("wand"))
        elif form in opt.RADIUS_FORMEN and e.get("art") in (BOHRUNG, SENKUNG, LANGLOCH, RECHTECK, SCHLITZ, POLYGON) \
                and not _z(e.get("gemessen")) and not parallel and e.get("wand") != "beide" and not e.get("muendung"):
            # 2D am Eckradius (Patrick 20.11.2026): reicht die Kontur in den Radius, wird sie außen breiter (innen
            # maßhaltig, 26.10.); Länge des Lochrands auf der Außenhaut wie im 3D und in der Abwicklung
            if radius_qs is None:
                from . import abwicklung as abw
                from .skizze import Querschnitt
                radius_qs = Querschnitt(profil)
                radius_qs = (radius_qs, abw.Mantel(radius_qs), abw.ringe(radius_qs), abw)
            q_, m_, ring_, abw = radius_qs
            try:
                f_r = abw.faktor_im_radius(q_, e, eingaben, laenge, ring_, m_) if m_.r else None
            except (ValueError, TypeError, ZeroDivisionError, AttributeError, KeyError):
                f_r = None
            if f_r:
                lg *= f_r
                masse += ", bis in den Eckradius (außen breiter)"
        hk_klasse = None        # 3D-Bohrung: Vorschubklasse nach Ø (die Ellipse ist nur längs größer, quer bleibt Ø)
        if mit_3d and e.get("d3") and e.get("art") == BOHRUNG:
            try:
                nl, nq, ges, h_ = dreid.neigung_begrenzen(e.get("neigung_l"), e.get("neigung_q"), maschine)
            except ValueError as f:
                fehler.append(f"Bohrung 3D: {f}")
                continue
            if not (_z(e.get("gemessen")) > 0 and not h_):
                lg = dreid.bohrung_laenge(_z(e.get("d")), ges)
            hk_klasse = _z(e.get("d")) or None
            hk = dreid.bohrung_huelle(_z(e.get("d")), ges)
            masse += f" 3D längs {zahl(nl, 1)}° quer {zahl(nq, 1)}°".replace("-", "−")
            if h_:
                hinweise_3d.append(f"Bohrung Ø {zahl(_z(e.get('d')), 2)}: {h_} Die Bohrung ist dann nicht maßhaltig.")
        elif mit_3d and e.get("d3"):        # jede andere Kontur schräg geschnitten (Patrick 30.11.2026)
            try:
                ng = dreid.kontur_neigung(e, maschine)
            except ValueError as f:
                fehler.append(f"{e.get('art')} 3D: {f}")
                continue
            if ng:
                masse += f" 3D längs {zahl(ng[0], 1)}° quer {zahl(ng[1], 1)}°".replace("-", "−")
                if ng[3]:
                    hinweise_3d.append(f"{e.get('art')}: {ng[3]} Die Kontur ist dann nicht maßhaltig.")
        if e.get("art") == TEXT_GRAVUR and e.get("ausschneiden"):    # D5: Schablonenschrift durchgeschnitten
            from . import gravur_text
            sch = gravur_text.schablone(e.get("text"), _z(e.get("hoehe")))
            if sch["einstiche"]:
                hk = _z(e.get("hoehe"))
                klasse = ("klein", "mittel", "groß")[kontur_klasse(hk, grenzen)]
                schritte.append(dict(text=f"{n} × Text ausgeschnitten (Schablonenschrift, {sch['stege']} Stege) "
                                          f"{masse}" + (f" ({e['text']})" if e.get("text") else ""),
                                     anzahl=n, laenge_stueck=sch["laenge"], laenge=n * sch["laenge"],
                                     einstiche=n * sch["einstiche"], huelle=hk, klasse=klasse, schaetzung=False,
                                     gerade=None, art=e["art"], eingabe=e))
                liste += [(hk, sch["laenge"] / sch["einstiche"])] * (n * sch["einstiche"])
                continue
        if e.get("art") in GRAVUREN:       # nicht im Schneidweg: zählt zur Gravurlänge
            gravur_zeilen += n * lg
            schritte.append(dict(text=f"{n} × {e['art']} {masse} (nicht im Schneidweg)" +
                                 (f" ({e['text']})" if e.get("text") else ""), anzahl=n, laenge_stueck=0.0, laenge=0.0,
                                 einstiche=0, huelle=None, klasse="Gravur", schaetzung=False, gerade=None, art=e["art"],
                                 eingabe=e))
            continue
        if e.get("art") == FLOWDRILL:      # nicht im Schneidweg: Markierung kommt über das Bohrbild dazu
            schritte.append(dict(text=f"{n} × {FLOWDRILL} Ø {masse}" + (f" ({e['text']})" if e.get("text") else ""),
                                 anzahl=n, laenge_stueck=0.0, laenge=0.0, einstiche=0, huelle=hk,
                                 klasse="Markierung", schaetzung=False, gerade=None, art=FLOWDRILL, eingabe=e))
            continue
        klasse = "groß" if hk is None else ("klein", "mittel", "groß")[kontur_klasse(hk_klasse or hk, grenzen)]
        if _z(e.get("gemessen")) > 0:
            masse = (masse + " (STEP gemessen)").strip()
        schritte.append(dict(text=f"{n} × {e.get('art')} {masse}".strip() + (f" ({e['text']})" if e.get("text") else ""),
                             anzahl=n, laenge_stueck=lg, laenge=n * lg, einstiche=0 if e.get("ende_teil") else n,
                             huelle=hk, klasse=klasse, schaetzung=False, gerade=None, art=e.get("art"), eingabe=e))
        liste += [(hk_klasse or hk if hk is not None else OHNE_HUELLE, lg)] * n
    # virtuelles Bauteil (step_schenkel): Stege und Längsschnitte sind schon gemessene Konturen
    sk = None if eingaben.get("stege_virtuell") else \
        schenkel_kuerzen(_messprofil(eingaben.get("schenkel_mess")) or messprofil_eingaben(eingaben), dict(profil),
                         _z(laenge) or _z(eingaben.get("l_step")))
    if sk and sk["schnitte"]:           # Winkel/U/C aus größerem Profil: Längsschnitte zwischen den Stegen
        lg_k = _z(laenge) or _z(eingaben.get("l_step"))
        for lg in sk["schnitte"]:
            schritte.append(dict(text=f"1 × Längsschnitt {zahl(lg, 1)} mm (Steg {zahl(STEG, 0)} mm an den Enden)",
                                 anzahl=1, laenge_stueck=lg, laenge=lg, einstiche=1, huelle=lg_k, klasse="groß",
                                 schaetzung=False, gerade=None, art="Längsschnitt", eingabe={}))
            liste.append((lg_k, lg))
        hinweise_ende.append(sk["text"])
    elif sk:
        hinweise_ende.append(sk["text"])
    gravur = _z(eingaben.get("gravur")) + gravur_zeilen     # weitere Gravur + Gravur-Zeilen
    a_s, b_s = schritte[0]["laenge"], schritte[1]["laenge"]
    innen = sum(lg for _, lg in liste)
    # Enden wie beim STEP-Import nach ihrem Hüllmaß in die Klassen (Patrick 20.10.2026; bis 0.9.19x im Rechner immer
    # Vorschub groß, die Einsparung gemeinsamer Schnitte rechnete aber mit der Klasse des Endes)
    kl = konturklassen([(hk, lg) for _, hk, lg in enden] + liste, grenzen)
    einstiche = 2 * n_ende + sum(s["einstiche"] for s in schritte[2:])
    felder = dict(schneidweg=round(a_s + b_s + innen, 1), einstiche=einstiche, a_schnitt=round(a_s, 1),
                  b_schnitt=round(b_s, 1), a_gerade="ja" if schritte[0]["gerade"] else "nein",
                  b_gerade="ja" if schritte[1]["gerade"] else "nein", innen=round(innen, 1),
                  gravur=round(gravur, 1) if gravur else None,
                  konturen=konturen_text(liste, enden),
                  kontur_grenzen=grenzen_text(grenzen), a_ende=gehrung["a"], b_ende=gehrung["b"], **kl)
    # Bohrungen und Gewinde-Vorschlag wie beim STEP-Import ('4xØ8,5', '4xM10')
    from .step import KERNLOCH, gewinde_vorschlag
    bohr = {}
    for s_ in schritte[2:]:
        if s_.get("art") == BOHRUNG:
            d = round(_z(s_["eingabe"].get("d")), 2)
            bohr[d] = bohr.get(d, 0) + s_["anzahl"]
    auto = {}                           # nur Bohrungen ohne Gewinde von Hand (Spalte Gewinde = automatisch)
    for s_ in schritte[2:]:
        if s_.get("art") == BOHRUNG and "gewinde" not in s_["eingabe"]:
            d = round(_z(s_["eingabe"].get("d")), 2)
            auto[d] = auto.get(d, 0) + s_["anzahl"]
    paare = "|".join(f"{d}:{n}" for d, n in sorted(auto.items()))
    felder["bohrungen"] = "; ".join(f"{n}xØ{zahl(d, 2)}" for d, n in sorted(bohr.items())) or None
    felder["gewinde_vorschlag"] = gewinde_vorschlag(paare, gewinde or KERNLOCH) or None
    senk = sum(s_["anzahl"] for s_ in schritte[2:] if s_.get("art") == SENKUNG)
    fl = sum(s_["anzahl"] for s_ in schritte[2:] if s_.get("art") == FLOWDRILL)
    hinweise = [f"{senk} Senkung(en): der Laser schneidet nur die Bohrung; Senken kommt beim Übernehmen als "
                "Zusatzarbeit in die Position."] if senk else []
    if fl:
        hinweise.append(f"{fl} Flowdrill: der Laser markiert nur (Gravur oder Loch Ø 0,5, kommt beim Übernehmen dazu); "
                        "Flowdrill kommt als Zusatzarbeit in die Position.")
    if richtung_fehlt:
        hinweise.append(f"{' und '.join(richtung_fehlt)}: längste Seite automatisch aus „gekippt über“ "
                        f"({', '.join(richtung_fehlt_text)}). Bei frei drehbaren Teilen (Schweißnaht ohne Vorgabe) "
                        "dreht die Optimierung das Teil passend und legt die Gehrungen ineinander. Nur wenn die Lage "
                        "fest ist (Werkstattpapiere, Bohrbild), die längste Seite von Hand wählen.")
    if umgestellt:
        hinweise_ende.append(f"{umgestellt} Kontur{'en' if umgestellt > 1 else ''} aus dem STEP-Import für "
                             f"{profil.get('profil_id') or 'das Profil'} neu gerechnet (anderer Querschnitt als gemessen)")
    if bleibt:
        hinweise_ende.append(f"{bleibt} Kontur{'en' if bleibt > 1 else ''} an einem anderen Querschnitt gemessen und "
                             "nicht umrechenbar: gemessene Länge gilt, bitte prüfen (gelb)")
    hinweise += hinweise_ende + hinweise_3d
    if nasen_plus:
        hinweise.append(f"Steckverbindung: Nasen am Ende, das Teil ist {zahl(nasen_plus, 1)} mm länger als bis zum "
                        "Stoß (in der Teilelänge enthalten)")
    laenge = None
    k = kn.lesen(eingaben)
    if k:                               # Knickrahmen: gestreckte Länge aus den Schenkeln
        try:
            r = kn.rahmen(k, profil)
            if not kn.passt(eingaben, r):
                raise ValueError("Knickrahmen: V-Ausschnitte wurden von Hand geändert und passen nicht mehr zu den "
                                 "Schenkeln. Mit „Knickrahmen …“ neu anlegen oder den Knickrahmen entfernen.")
            laenge = round(r["laenge"], 1)
            hinweise.insert(0, f"Knickrahmen: {kn.kurz(r)}; die Teilelänge wird beim Übernehmen gesetzt")
            if r["enden"]:
                hinweise.insert(1, "Knickrahmen geschlossen: Stoß schweißen, Zusatzarbeit Schweißen in der Position "
                                   "eintragen")
        except ValueError as f:
            fehler.append(str(f))
    return dict(schritte=schritte, felder=felder, schneidweg=felder["schneidweg"], einstiche=einstiche,
                schaetzung=any(s["schaetzung"] for s in schritte), fehler=fehler, hinweise=hinweise,
                hinweise_3d=hinweise_3d, laenge=laenge, knicke=kn.anzahl(eingaben))


def aus_position(e, p, profil):
    """Eingaben e (positionen.technik) um die gespeicherten Werte der Position ergänzen, wenn der Rechner sie noch
    nicht kennt (STEP-Import vor 0.6.29 oder ohne Konturliste, Gravur aus dem Import): Enden mit der gemessenen Länge
    (a_schnitt/b_schnitt) und der Gehrung aus a_ende/b_ende, Gravur, Innenkonturen aus der Konturliste (Hüllmaß ×
    Schnittlänge): Bohrung, wenn die Länge π × Hüllmaß ist, sonst sonstige Kontur; gleiche Konturen als eine Zeile mit
    Anzahl, Lage unbekannt (in der Skizze verteilt). Eingaben des Rechners selbst (Quelle Schneidweg-Rechner) bleiben,
    wie sie sind. Ergebnis: neue Eingaben (Kopie) und ob etwas aus der Position kam."""
    from .rechnen import konturen_lesen
    e = json.loads(json.dumps(e))
    if e.get("quelle") == QUELLE:
        return e, False
    liste = konturen_lesen(p.get("konturen"), True)
    huelle_ende = {a: hk for a, hk, _ in liste if a}
    neu = False
    for s, schnitt, gerade, feld, kenn in (("a", "a_schnitt", "a_gerade", "a_ende", "A"),
                                           ("b", "b_schnitt", "b_gerade", "b_ende", "E")):
        if _z(e[s].get("gemessen")) or e[s].get("winkel") or _z(p.get(schnitt)) <= 0:
            continue
        x = dict(gemessen=round(_z(p[schnitt]), 2), form="gerade" if p.get(gerade) == "ja" else "nicht gerade")
        if huelle_ende.get(kenn):
            x["huelle_gemessen"] = huelle_ende[kenn]
        g = naht.ende_lesen(p.get(feld))
        if g:
            x.update(winkel=g[0], richtung=g[1], form="Gehrung", achse=achse_zu_richtung(profil, g[1]))
        e[s], neu = x, True
    if not e.get("gravur") and _z(p.get("gravur")) > 0:
        e["gravur"], neu = round(_z(p["gravur"]), 1), True
    if not e["konturen"] and e.get("quelle") != QUELLE_STEP:
        zeilen = {}
        for art, hk, lg in liste:
            if not art and lg > 0:
                zeilen[(hk, lg)] = zeilen.get((hk, lg), 0) + 1
        for (hk, lg), n in zeilen.items():
            k = dict(anzahl=n, gemessen=round(lg, 2), text="aus STEP, Lage unbekannt")
            if hk < OHNE_HUELLE:
                k["huelle_gemessen"] = hk
            rund = dreid.bohrung_2d_rundrohr(hk, profil.get("a"), profil.get("wand")) \
                if (profil or {}).get("form") == "Rundrohr" and hk > 0 else None
            if hk > 0 and any(abs(lg - v) <= max(0.15, 0.01 * lg) for v in (math.pi * hk, rund) if v):
                k.update(art=BOHRUNG, d=hk)
            else:
                k.update(art=SONSTIGE, laenge=round(lg, 2), huelle=hk if hk < OHNE_HUELLE else None)
            e["konturen"].append(k)
            neu = True
    return e, neu


def achse_zu_richtung(profil, richtung):
    """Gehrungsachse passend zur Richtung (Rechteckrohr Breitseite oben: 0°/180° kippt über die kürzere Seite)."""
    a, b = _z(profil.get("a")), _z(profil.get("b")) or _z(profil.get("a"))
    quer = min(a, b) if float(richtung) % 180 == 0 else max(a, b)
    return ACHSEN[0] if abs(quer - a) < 1e-6 else ACHSEN[1]


def gegen_text(g):
    """Kurztext eines Gegenrohrs (Ende oder Durchbruch), z. B. „Ø 60,3 schräg 30°, Versatz 10“."""
    from .rechnen import zahl
    d, t = _z(g.get("d")), _z(g.get("t"))
    text = f"{zahl(d, 1)} × {zahl(t, 1)}" if t else f"Ø {zahl(d, 1)}"
    if _z(g.get("winkel")):
        text += f" schräg {zahl(_z(g['winkel']), 1)}°"
    if _z(g.get("versatz")):
        text += f", Versatz {zahl(_z(g['versatz']), 1)}"
    if g.get("lage") == "senkrecht":
        text += ", senkrecht"
    if _z(g.get("drehung")):
        text += f", gedreht {zahl(_z(g['drehung']), 1)}°"
    if _z(g.get("spalt")):
        text += f", Spalt {zahl(_z(g['spalt']), 1)}"
    if g.get("kontakt") == "innen":
        text += ", Kontakt innen"
    if isinstance(g.get("zweites"), dict) and _z(g["zweites"].get("d")) > 0:   # Y-/K-Knoten (Stufe 2 S2, B07)
        z = g["zweites"]
        text += f" und {gegen_text(z)}" + (f", Abstand {zahl(_z(z['abstand']), 1)}" if _z(z.get("abstand")) else "")
    return text


def durchbruch_ergaenzen(z, profil):
    """Konturzeile Durchbruch mit Schnittlänge, Hüllmaß und Umriss für das Profil (durchdringung.durchbruch_umriss);
    passt das Gegenrohr nicht, steht der Grund in fehler_dd (der Rechner meldet ihn)."""
    from . import durchdringung as dd, skizze as sk
    z = {k_: v for k_, v in z.items() if k_ not in ("umriss", "laenge_dd", "huelle_dd", "fehler_dd")}
    if _z(z.get("d")) <= 0:
        return z
    qs = sk.Querschnitt(profil)
    versatz = _z(z.get("versatz")) if qs.r else _z(z.get("q"))
    try:
        r = dd.durchbruch_umriss(qs, z.get("seite"), dict(d=z.get("d"), t=z.get("t"), r=z.get("r_gegen"),
                                                         winkel=z.get("winkel")), versatz)
    except (ValueError, ZeroDivisionError) as f:
        return dict(z, fehler_dd=f"Durchbruch: {str(f).replace('Durchdringung: ', '')}")
    return dict(z, umriss=r["umriss"], laenge_dd=round(r["laenge"], 3), huelle_dd=round(r["huelle"], 3))


AUSSCHNITT_FELDER = ("umriss", "laenge_as", "huelle_as", "fehler_as", "hinweis_as", "tiefe_ist", "wand", "kopien")


def ausschnitt_ergaenzen(z, profil):
    """Konturzeile Ausschnitt mit Tiefe mit Schnittlänge, Hüllmaß, Umriss und erreichter Tiefe für das Profil
    (ausschnitt.umriss); vollständiger Durchbruch ohne Seitenwand = beide Wände. Ist der Ausschnitt nicht ausführbar,
    steht der Grund in fehler_as (der Rechner meldet ihn)."""
    from . import ausschnitt, skizze as sk
    z = {k_: v for k_, v in z.items() if k_ not in AUSSCHNITT_FELDER}
    try:
        qs = sk.Querschnitt(profil)
        r = ausschnitt.umriss(qs, z)
    except (ValueError, ZeroDivisionError, TypeError) as f:
        return dict(z, fehler_as=str(f) or "Ausschnitt mit Tiefe: nicht ausführbar.")
    z = dict(z, umriss=r["umriss"], laenge_as=round(r["laenge"], 3), huelle_as=round(r["huelle"], 3),
             tiefe_ist=r["tiefe_ist"])
    if r["hinweise"]:
        z["hinweis_as"] = r["hinweise"]
    if r["beide"]:
        z["wand"] = "beide"
        kopien = sk.umlauf(qs, z)
        if kopien:
            z["kopien"] = kopien
    return z


def ausschnitt_text(e):
    """Kurztext der Maße eines Ausschnitts mit Tiefe (Schrittliste, Skizze)."""
    from . import ausschnitt
    from .rechnen import zahl
    f = ausschnitt.form(e)
    b, h = zahl(_z(e.get("b")), 2), zahl(_z(e.get("h")), 2)
    text = {"Rund": f"rund Ø {b}", "Langloch": f"Langloch {b} × {h}",
            "Polygon": f"Polygon {len(punkte_roh(e.get('eckpunkte')))} Eckpunkte"}.get(f, f"{b} × {h}")
    text += f", {zahl(_z(e.get('tiefe')), 2)} mm tief"
    if e.get("umgekehrt"):
        text += " von der Gegenseite"
    if e.get("wand") == "beide":
        text += " (vollständiger Durchbruch)"
    return text


def v_ergaenzen(eingaben, profil):
    """Eingaben mit Querschnitt und Umriss je V-Ausschnitt und Durchbruch für das Profil (Skizze, Prüfung,
    Zeichnung); Zeilen, die zum Profil nicht passen, bleiben ohne (der Rechner meldet sie)."""
    from . import knickrahmen as kn
    if not any(z.get("art") in (V_AUSSCHNITT, DURCHBRUCH, AUSSCHNITT) for z in eingaben.get("konturen") or ()):
        return eingaben
    konturen = []
    for z in eingaben["konturen"]:
        if z.get("art") == V_AUSSCHNITT:
            try:
                z = kn.zeile_ergaenzen(z, profil)
            except ValueError:
                z = {k_: v for k_, v in z.items() if k_ not in ("qs", "umriss")}
        elif z.get("art") == DURCHBRUCH:
            z = durchbruch_ergaenzen(z, profil)
        elif z.get("art") == AUSSCHNITT:
            z = ausschnitt_ergaenzen(z, profil)
        konturen.append(z)
    return dict(eingaben, konturen=konturen)


# Messwerte des STEP-Imports ohne eigenes Feld im Schneidweg-Rechner: bleiben beim Speichern erhalten
DURCHREICHEN = ("l_step", "schenkel_mess", "stege_virtuell", "offen_virtuell", "volumen_teil", "volumen_gezeichnet",
                "volumen_step", "step_datei", "step_koerper", "c_lippe", "c_lippe_profil", "ursprung",
                "teil_schneiden",       # Schneiden je Teil (schneidfolge.TEIL, Eigenschaften des Teils)
                "ende_a",               # Ende A/B im Editor gewählt (step_einstellungen.ENDE_A_WAHL, 29.11.2026)
                "fase_step", "fase_step_profil")     # Kastenrohr mit 45°-Fasen statt Eckradien (Paket 3.2, 24.12.)
URSPRUNG = "ursprung"       # Eingaben wie aus STEP/DXF importiert (Editor: Zurücksetzen auf den Ursprung, 03.11.2026)


def ursprung_merken(technik, neu=False):
    """technik (JSON-Text oder dict) mit dem Importstand unter 'ursprung' (ohne ihn selbst und ohne Quelle); neu=True
    ersetzt einen vorhandenen (neuer Import). Ergebnis im selben Typ wie technik."""
    text = isinstance(technik, str)
    try:
        d = json.loads(technik) if text else dict(technik or {})
    except (TypeError, ValueError):
        return technik
    if not isinstance(d, dict) or (URSPRUNG in d and not neu):
        return technik
    d[URSPRUNG] = json.loads(json.dumps({k: v for k, v in d.items() if k not in (URSPRUNG, "quelle")}))
    return json.dumps(d, ensure_ascii=False) if text else d


def speichern(eingaben):
    """Eingaben als JSON für positionen.technik (mit Quelle). Der Außenradius gehört dem Angebot (angebote.radien,
    je Profil + Werkstoff) und wird nicht je Position gespeichert."""
    return json.dumps({k: v for k, v in dict(eingaben, quelle=QUELLE).items() if k != "r_aussen"}, ensure_ascii=False)


def angenommene_richtung(profil, achse):
    """Richtung (am längsten …) für eine Gehrung ohne Angabe: die erste, die zur Gehrungsachse passt (Rechteckrohr:
    0° kippt über die kürzere Seite, 90° über die längere). Nur für frei drehbare Teile (rechnen.gruppen_bilden):
    dort legt die Optimierung mit Drehung um 180° bzw. 90° jede Lage gleich gut ineinander."""
    for r in (0, 90):
        if achse_zu_richtung(profil, r) == (achse or ACHSEN[0]):
            return r
    return 0


def mit_angenommener_richtung(eingaben, profil):
    """Eingaben für Skizze und Zeichnung: Enden mit Gehrung und Richtung "automatisch" bekommen die angenommene
    Richtung (wie die Optimierung, angenommene_richtung); gespeichert bleibt None."""
    if (profil or {}).get("form") not in MIT_RICHTUNG:
        return eingaben
    neu = dict(eingaben)
    for s in ("a", "b"):
        e = neu.get(s)
        if isinstance(e, dict) and e.get("richtung") is None and not _z(e.get("sattel")) \
                and 0 < abs(_z(e.get("winkel"))) < 80:
            neu[s] = dict(e, richtung=angenommene_richtung(profil, e.get("achse")), richtung_auto=True)
    return neu


def gehrung_ohne_richtung(technik, seite, profil):
    """(Winkel, angenommene Richtung) für ein Ende, das im Schneidweg-Rechner eine Gehrung ohne Richtung hat
    (Rund-, Quadrat-, Rechteckrohr, keine Ausklinkung), sonst None."""
    if (profil or {}).get("form") not in MIT_RICHTUNG:
        return None
    e = lesen(technik).get(seite) or {}
    if not isinstance(e, dict) or e.get("richtung") is not None or _z(e.get("sattel")) or _z(e.get("gemessen")):
        return None
    w = abs(_z(e.get("winkel")))
    return (w, angenommene_richtung(profil, e.get("achse"))) if 0 < w < 80 else None
