"""Normprofile (Walzprofile) für die Zuordnung beim STEP-Import und die Querschnittsfläche im Programm.

Werte nach den üblichen Maßtabellen (EN 10365 für IPE, IPN, HEA, HEB, HEM, UPN; EN 10056-1 für Winkel; EN 10055 für
T-Profile): h Höhe, b Breite, tw Stegdicke, tf Flanschdicke (bei geneigten Flanschen IPN/UPN der Normwert), r
Ausrundung, A Querschnitt [cm²]. Stichproben gegen die Lieferantentabelle prüfen (Patrick 20.10.2026, Frage 3 a).

Zuordnung (zuordnen): nur wenn h und b auf ±0,5 mm, Steg- und Flanschdicke auf ±0,3 mm (geneigte Flansche ±0,6 mm)
und die gemessene Querschnittsfläche auf 3 % zur Tabelle passen. Sonst bleibt es ein Profil mit den gemessenen Maßen.
Die Datei hat keine Abhängigkeiten: die STEP-Messung (STEP-Import.exe) nutzt sie mit.
"""
import math
import re

TOL_HB = 0.5        # mm
TOL_T = 0.3         # mm
TOL_T_GENEIGT = 0.6 # mm (IPN, UPN, T: Flanschdicke an der Messstelle weicht vom Normwert etwas ab)
TOL_A = 0.03        # Anteil

# Reihe: (Name je Größe, Profilform, geneigte Flansche, {Größe: (h, b, tw, tf, r, A cm²)})
_IPE = {80: (80, 46, 3.8, 5.2, 5, 7.64), 100: (100, 55, 4.1, 5.7, 7, 10.3), 120: (120, 64, 4.4, 6.3, 7, 13.2),
        140: (140, 73, 4.7, 6.9, 7, 16.4), 160: (160, 82, 5.0, 7.4, 9, 20.1), 180: (180, 91, 5.3, 8.0, 9, 23.9),
        200: (200, 100, 5.6, 8.5, 12, 28.5), 220: (220, 110, 5.9, 9.2, 12, 33.4), 240: (240, 120, 6.2, 9.8, 15, 39.1),
        270: (270, 135, 6.6, 10.2, 15, 45.9), 300: (300, 150, 7.1, 10.7, 15, 53.8), 330: (330, 160, 7.5, 11.5, 18, 62.6),
        360: (360, 170, 8.0, 12.7, 18, 72.7), 400: (400, 180, 8.6, 13.5, 21, 84.5), 450: (450, 190, 9.4, 14.6, 21, 98.8),
        500: (500, 200, 10.2, 16.0, 21, 116.0), 550: (550, 210, 11.1, 17.2, 24, 134.0),
        600: (600, 220, 12.0, 19.0, 24, 156.0)}
_HEA = {100: (96, 100, 5.0, 8.0, 12, 21.2), 120: (114, 120, 5.0, 8.0, 12, 25.3), 140: (133, 140, 5.5, 8.5, 12, 31.4),
        160: (152, 160, 6.0, 9.0, 15, 38.8), 180: (171, 180, 6.0, 9.5, 15, 45.3), 200: (190, 200, 6.5, 10.0, 18, 53.8),
        220: (210, 220, 7.0, 11.0, 18, 64.3), 240: (230, 240, 7.5, 12.0, 21, 76.8), 260: (250, 260, 7.5, 12.5, 24, 86.8),
        280: (270, 280, 8.0, 13.0, 24, 97.3), 300: (290, 300, 8.5, 14.0, 27, 112.5),
        320: (310, 300, 9.0, 15.5, 27, 124.4), 340: (330, 300, 9.5, 16.5, 27, 133.5),
        360: (350, 300, 10.0, 17.5, 27, 142.8), 400: (390, 300, 11.0, 19.0, 27, 159.0),
        450: (440, 300, 11.5, 21.0, 27, 178.0), 500: (490, 300, 12.0, 23.0, 27, 197.5),
        550: (540, 300, 12.5, 24.0, 27, 211.8), 600: (590, 300, 13.0, 25.0, 27, 226.5)}
_HEB = {100: (100, 100, 6.0, 10.0, 12, 26.0), 120: (120, 120, 6.5, 11.0, 12, 34.0), 140: (140, 140, 7.0, 12.0, 12, 43.0),
        160: (160, 160, 8.0, 13.0, 15, 54.3), 180: (180, 180, 8.5, 14.0, 15, 65.3), 200: (200, 200, 9.0, 15.0, 18, 78.1),
        220: (220, 220, 9.5, 16.0, 18, 91.0), 240: (240, 240, 10.0, 17.0, 21, 106.0),
        260: (260, 260, 10.0, 17.5, 24, 118.4), 280: (280, 280, 10.5, 18.0, 24, 131.4),
        300: (300, 300, 11.0, 19.0, 27, 149.1), 320: (320, 300, 11.5, 20.5, 27, 161.3),
        340: (340, 300, 12.0, 21.5, 27, 170.9), 360: (360, 300, 12.5, 22.5, 27, 180.6),
        400: (400, 300, 13.5, 24.0, 27, 197.8), 450: (450, 300, 14.0, 26.0, 27, 218.0),
        500: (500, 300, 14.5, 28.0, 27, 238.6), 550: (550, 300, 15.0, 29.0, 27, 254.1),
        600: (600, 300, 15.5, 30.0, 27, 270.0)}
_HEM = {100: (120, 106, 12.0, 20.0, 12, 53.2), 120: (140, 126, 12.5, 21.0, 12, 66.4),
        140: (160, 146, 13.0, 22.0, 12, 80.6), 160: (180, 166, 14.0, 23.0, 15, 97.1),
        180: (200, 186, 14.5, 24.0, 15, 113.3), 200: (220, 206, 15.0, 25.0, 18, 131.3),
        220: (240, 226, 15.5, 26.0, 18, 149.4), 240: (270, 248, 18.0, 32.0, 21, 199.6),
        260: (290, 268, 18.0, 32.5, 24, 219.6), 280: (310, 288, 18.5, 33.0, 24, 240.2),
        300: (340, 310, 21.0, 39.0, 27, 303.1), 320: (359, 309, 21.0, 40.0, 27, 312.0),
        340: (377, 309, 21.0, 40.0, 27, 315.8), 360: (395, 308, 21.0, 40.0, 27, 318.8),
        400: (432, 307, 21.0, 40.0, 27, 325.8), 450: (478, 307, 21.0, 40.0, 27, 335.4),
        500: (524, 306, 21.0, 40.0, 27, 344.3), 550: (572, 306, 21.0, 40.0, 27, 354.4),
        600: (620, 305, 21.0, 40.0, 27, 363.7)}
_IPN = {80: (80, 42, 3.9, 5.9, 3.9, 7.57), 100: (100, 50, 4.5, 6.8, 4.5, 10.6), 120: (120, 58, 5.1, 7.7, 5.1, 14.2),
        140: (140, 66, 5.7, 8.6, 5.7, 18.2), 160: (160, 74, 6.3, 9.5, 6.3, 22.8), 180: (180, 82, 6.9, 10.4, 6.9, 27.9),
        200: (200, 90, 7.5, 11.3, 7.5, 33.4), 220: (220, 98, 8.1, 12.2, 8.1, 39.5), 240: (240, 106, 8.7, 13.1, 8.7, 46.1),
        260: (260, 113, 9.4, 14.1, 9.4, 53.3), 280: (280, 119, 10.1, 15.2, 10.1, 61.0),
        300: (300, 125, 10.8, 16.2, 10.8, 69.0), 320: (320, 131, 11.5, 17.3, 11.5, 77.7),
        340: (340, 137, 12.2, 18.3, 12.2, 86.7), 360: (360, 143, 13.0, 19.5, 13.0, 97.0),
        380: (380, 149, 13.7, 20.5, 13.7, 107.0), 400: (400, 155, 14.4, 21.6, 14.4, 118.0),
        450: (450, 170, 16.2, 24.3, 16.2, 147.0), 500: (500, 185, 18.0, 27.0, 18.0, 179.0),
        550: (550, 200, 19.0, 30.0, 19.0, 212.0), 600: (600, 215, 21.6, 32.4, 21.6, 254.0)}
# UPN nach DIN 1026-1 / EN 10365, kleine Größen (U 30x15 … U 60) nach DIN 1026-1 (Patrick 31.10.2026: „U-Profile als
# Standard bis UNP 200“; Name wie bisher 'UPN …', 'UNP …' und 'U …' werden beim Tippen ebenso erkannt, normname)
_UPN = {"30x15": (30, 15, 4.0, 4.5, 4.5, 2.21), 30: (30, 33, 5.0, 7.0, 7.0, 5.44), "40x20": (40, 20, 5.0, 5.5, 5.5, 3.66),
        40: (40, 35, 5.0, 7.0, 7.0, 6.21), "50x25": (50, 25, 5.0, 6.0, 6.0, 4.92), 50: (50, 38, 5.0, 7.0, 7.0, 7.12),
        60: (60, 30, 6.0, 6.0, 6.0, 6.46), 65: (65, 42, 5.5, 7.5, 7.5, 9.03), 80: (80, 45, 6.0, 8.0, 8.0, 11.0),
        100: (100, 50, 6.0, 8.5, 8.5, 13.5), 120: (120, 55, 7.0, 9.0, 9.0, 17.0), 140: (140, 60, 7.0, 10.0, 10.0, 20.4),
        160: (160, 65, 7.5, 10.5, 10.5, 24.0), 180: (180, 70, 8.0, 11.0, 11.0, 28.0),
        200: (200, 75, 8.5, 11.5, 11.5, 32.2), 220: (220, 80, 9.0, 12.5, 12.5, 37.4),
        240: (240, 85, 9.5, 13.0, 13.0, 42.3), 260: (260, 90, 10.0, 14.0, 14.0, 48.3),
        280: (280, 95, 10.0, 15.0, 15.0, 53.3), 300: (300, 100, 10.0, 16.0, 16.0, 58.8),
        320: (320, 100, 14.0, 17.5, 17.5, 75.8), 350: (350, 100, 14.0, 16.0, 16.0, 77.3),
        380: (380, 102, 13.5, 16.0, 16.0, 80.4), 400: (400, 110, 14.0, 18.0, 18.0, 91.5)}
# UPN 50-160 mit den Steg-/Flanschdicken aus Patricks Händlertabelle (03.11.2026, Bild UNP_Liste_Patrick.jpg; Gewichte
# wie DIN 1026-1): ein so gezeichnetes Profil wird ebenso als UPN erkannt (ohne Flächenprüfung)
UPN_HAENDLER = {50: (4.4, 7.0), 65: (4.4, 7.0), 80: (4.5, 7.5), 100: (5.0, 7.5), 120: (5.0, 8.0), 140: (5.5, 8.5),
                160: (5.5, 9.0)}
# T-Profile EN 10055 (h = b, Steg- und Flanschdicke gleich)
_T = {30: (30, 30, 4.0, 4.0, 4.0, 2.26), 35: (35, 35, 4.5, 4.5, 4.5, 2.97), 40: (40, 40, 5.0, 5.0, 5.0, 3.77),
      45: (45, 45, 5.5, 5.5, 5.5, 4.67), 50: (50, 50, 6.0, 6.0, 6.0, 5.66), 60: (60, 60, 7.0, 7.0, 7.0, 7.94),
      70: (70, 70, 8.0, 8.0, 8.0, 10.6), 80: (80, 80, 9.0, 9.0, 9.0, 13.6), 100: (100, 100, 11.0, 11.0, 11.0, 20.9),
      120: (120, 120, 13.0, 13.0, 13.0, 29.6), 140: (140, 140, 15.0, 15.0, 15.0, 39.9)}

REIHEN = (("IPE", "I-/H-Träger", False, _IPE), ("HEA", "I-/H-Träger", False, _HEA),
          ("HEB", "I-/H-Träger", False, _HEB), ("HEM", "I-/H-Träger", False, _HEM),
          ("IPN", "I-/H-Träger", True, _IPN), ("UPN", "U-Profil", True, _UPN), ("T", "T-Profil", True, _T))

# Winkel EN 10056-1: (a, b, t) – gleich- und ungleichschenklig; Name 'L a x b x t'
WINKEL = ((20, 20, 3), (25, 25, 3), (25, 25, 4), (30, 30, 3), (30, 30, 4), (35, 35, 4), (40, 40, 4), (40, 40, 5),
          (45, 45, 4.5), (50, 50, 5), (50, 50, 6), (60, 60, 6), (60, 60, 8), (65, 65, 7), (70, 70, 7), (75, 75, 8),
          (80, 80, 8), (80, 80, 10), (90, 90, 9), (100, 100, 10), (100, 100, 12), (120, 120, 10), (120, 120, 12),
          (150, 150, 12), (150, 150, 15), (200, 200, 20),
          (60, 40, 5), (60, 40, 6), (75, 50, 6), (75, 50, 8), (80, 40, 6), (80, 60, 7), (100, 50, 8), (100, 65, 7),
          (100, 75, 8), (100, 75, 10), (120, 80, 8), (120, 80, 10), (150, 75, 9), (150, 90, 10), (150, 100, 10),
          (200, 100, 10))


# Kantprofile (kaltgeformt aus Blech). Patrick 03.11.2026: „Kant-U/C/L als Standard“ – ein gekantetes Profil mit
# diesen Maßen bleibt Profil (Rohrlaser), ein anderes Kantteil mit Biegeradien wird Blech gekantet.
# U-Stahl nach Patricks Liste (03.11.2026, Bild U-Stahl_Liste_Patrick.jpg): (h, b, t, kg/m, rundkantig); h = Steg.
U_STAHL = ((15, 15, 1.5, 0.47, True), (20, 20, 1.5, 0.65, True), (20, 20, 2, 0.88, False), (23, 23, 1.5, 0.76, True),
           (25, 25, 1.5, 0.83, True), (25, 25, 2, 1.12, True), (28, 28, 1.5, 0.93, True), (30, 20, 4, 1.98, False),
           (30, 30, 1.5, 1.00, True), (30, 30, 2, 1.35, True), (30, 30, 3, 1.98, False), (36, 36, 3, 2.40, True),
           (40, 20, 3, 1.67, True), (40, 25, 3, 1.83, True), (40, 35, 4, 2.97, True), (40, 40, 2, 1.78, True),
           (40, 40, 3, 2.57, True), (46, 45, 3, 2.90, True), (50, 25, 3, 2.22, False), (50, 30, 4, 3.21, False),
           (50, 40, 4, 3.67, True), (50, 50, 4, 4.47, False), (54, 45, 4, 4.03, True), (60, 30, 3, 2.72, True),
           (60, 40, 4, 3.97, True), (60, 55, 5, 6.29, True), (62, 45, 4, 4.30, True), (70, 50, 4, 4.87, True),
           (80, 50, 4, 5.30, True), (90, 50, 5, 6.70, True), (100, 50, 5, 7.07, True), (120, 50, 4, 6.50, True),
           (120, 60, 6, 10.20, True))
# Kant-C (h, b, c, t; c = Abkantung) und Kant-L (a, b, t): gängige Lagermaße DIN EN 10162, Innenradius etwa = Dicke
KANT_C = ((50, 40, 15, 2), (60, 30, 10, 2), (80, 40, 15, 2), (80, 40, 15, 3), (100, 50, 15, 2), (100, 50, 20, 3),
          (120, 50, 20, 3), (140, 60, 20, 3), (160, 60, 20, 3), (180, 70, 20, 3), (200, 70, 20, 3))
KANT_L = ((20, 20, 2), (30, 30, 2), (30, 30, 3), (40, 40, 2), (40, 40, 3), (50, 50, 2), (50, 50, 3), (60, 60, 3),
          (60, 40, 3), (80, 40, 3), (80, 80, 4), (100, 50, 4), (100, 100, 5))
KANT_REIHEN = ("U-Stahl", "Kant-C", "Kant-L")
_ECKE = 3 - 3 * math.pi / 4      # je Biegung (Innenradius = Dicke) weniger Fläche als die scharfe Ecke, × t²


# Halfenschienen (Ankerschienen, warmgewalzt; Patrick 03.12.2026: „nicht als Rechteckrohr erkennen sondern als
# Halfenschiene“, Prüfsammlung AE00-CC10_30_00_035/039/042 = 39,5 × 23, Schlitz 18). Name je Größe: (b Breite,
# h Höhe, s Schlitz) nach Händlerkatalog HALFEN HTA/HZA; 40/22 auch als 40 × 22 (Zeichnung bullfix Profil 40/22).
HALFEN = {"28/15": (28.0, 15.2, 12.0), "38/17": (38.0, 17.5, 18.0), "40/22": (39.75, 22.5, 18.0),
          "40/25": (40.0, 25.0, 18.0), "50/30": (49.5, 30.0, 22.25), "52/34": (52.5, 33.5, 22.5),
          "54/33": (54.0, 33.0, 22.0), "72/48": (72.0, 48.5, 33.0), "29/20": (29.0, 20.0, 14.0),
          "38/23": (38.0, 23.0, 18.0), "41/22": (41.3, 20.5, 22.3)}
HALFEN_NAME = "Halfenschiene"
TOL_HALFEN = 1.0            # mm je Maß (Breite, Höhe, Schlitz)
HALFEN_LIPPE = 1.4          # Lippen mindestens so viel dicker als die dünnste Wand (warmgewalzt, schräge Lippen)


def halfenschiene(b, h, schlitz, wand_min=None, wand_max=None):
    """Name der Halfenschiene ('Halfenschiene 40/22') zu einem gemessenen C-Profil oder None: Breite (Seite mit dem
    Schlitz), Höhe und Schlitzbreite je auf ±1 mm wie in der Tabelle und, wenn gemessen, Lippen deutlich dicker als
    die Wand (ein Rechteckrohr mit gelasertem Schlitz hat überall dieselbe Wand und bleibt C-Profil/Rohr)."""
    try:
        b, h, schlitz = float(b), float(h), float(schlitz)
    except (TypeError, ValueError):
        return None
    if wand_min is not None and wand_max is not None and not (0 < wand_min and wand_max >= HALFEN_LIPPE * wand_min):
        return None
    best = None
    for groesse, (nb, nh, ns) in HALFEN.items():
        abw = (abs(b - nb), abs(h - nh), abs(schlitz - ns))
        if max(abw) <= TOL_HALFEN and (best is None or sum(abw) < best[0]):
            best = (sum(abw), groesse)
    return f"{HALFEN_NAME} {best[1]}" if best else None


def _kant_flaeche(form, h, b, t, c=0.0):
    """Querschnitt [mm²] eines Kantprofils (Innenradius = Dicke): scharfkantig gerechnet minus die Biegungen."""
    if form == "U-Profil":
        return t * (h + 2 * b - 2 * t) - 2 * _ECKE * t * t
    if form == "C-Profil":
        return t * (h + 2 * b + 2 * c - 4 * t) - 4 * _ECKE * t * t
    return t * (h + b - t) - _ECKE * t * t


def _name(reihe, groesse):
    return f"{reihe} {groesse}"


def alle():
    """Alle Normprofile mit Querschnitt: {Name: dict(reihe, form, h, b, tw, tf, r, flaeche mm², geneigt)}."""
    out = {}
    for reihe, form, geneigt, tab in REIHEN:
        for g, (h, b, tw, tf, r, a) in tab.items():
            out[_name(reihe, g)] = dict(reihe=reihe, form=form, h=h, b=b, tw=tw, tf=tf, r=r, flaeche=round(a * 100, 2),
                                        geneigt=geneigt)
            if reihe == "UPN" and g in UPN_HAENDLER:
                out[_name(reihe, g)]["haendler"] = UPN_HAENDLER[g]
    for a, b, t in WINKEL:
        n = f"L {a:g}x{b:g}x{t:g}"
        out[n] = dict(reihe="L", form="L-Profil", h=a, b=b, tw=t, tf=t, r=None, flaeche=None, geneigt=False)
    for h, b, t, kg, rund in U_STAHL:
        out[f"U-Stahl {h:g}x{b:g}x{t:g}".replace(".", ",")] = dict(reihe="U-Stahl", form="U-Profil", h=h, b=b, tw=t, tf=t,
                                                 r=t if rund else 0.0, c=0.0, geneigt=False, kant=True,
                                                 rundkantig=rund, flaeche=round(kg / 7.85 * 1000, 2))
    for reihe, form, tab in (("Kant-C", "C-Profil", KANT_C), ("Kant-L", "L-Profil", KANT_L)):
        for z in tab:
            h, b, t = z[0], z[1], z[-1]
            c = z[2] if len(z) == 4 else 0.0
            # Fläche nur für die Stammdaten (Gewicht); die Zuordnung prüft sie nicht (Biegeradien je Hersteller)
            out[f"{reihe} " + "x".join(f"{x:g}" for x in z).replace(".", ",")] = dict(
                reihe=reihe, form=form, h=h, b=b, tw=t, tf=t, r=t, c=c, geneigt=False, kant=True,
                flaeche=round(_kant_flaeche(form, h, b, t, c), 2))
    return out


NORM = alle()


# andere Schreibweisen der U-Profile (Patrick schreibt „UNP“, Lieferanten oft „U 100“)
_U_ALIAS = re.compile(r"(?:UPN|UNP|U)\s*(\d+(?:\s*[x×]\s*\d+)?)", re.IGNORECASE)
# Reihe, die in den Stammdaten „Profile“ als Standard steht (Patrick 31.10.2026: „U-Profile als Standard bis UNP
# 200“, Plan 1a: ganze Reihe DIN 1026-1 bis UPN 200); Datenbank._normprofile_anpassen trägt fehlende einmal ein
STANDARD_STAMMDATEN = tuple(f"UPN {g}" for g in _UPN if not isinstance(g, int) or g <= 200)
# Kantprofile als Standard in den Stammdaten (Patrick 03.11.2026), eigener Stand (Datenbank: kantprofile_stand)
KANT_STAMMDATEN = tuple(n for n, d in NORM.items() if d.get("kant"))
STANDARD_BEMERKUNG = "Normprofil DIN 1026-1 (Standard)"
KANT_BEMERKUNG = "Kantprofil DIN EN 10162 (Standard)"
U_STAHL_BEMERKUNG = "U-Stahl {} (Standard, Liste Patrick 03.11.2026)"


def normname(name):
    """Name der Normtabelle zu einer Eingabe: 'UNP 100', 'U100', 'upn 100', 'U 30 x 15' -> 'UPN 100' bzw.
    'UPN 30x15'; sonst die Eingabe mit einfachen Leerzeichen."""
    t = " ".join(str(name or "").split())
    if t in NORM:
        return t
    m = _U_ALIAS.fullmatch(t)
    if m:
        n = "UPN " + re.sub(r"\s*[x×]\s*", "x", m.group(1))
        if n in NORM:
            return n
    return t


def daten(name):
    """Normprofil zum Namen (z. B. 'IPE 200', 'HEB 160', 'UPN 100', 'T 50'; auch 'UNP 100', 'U 100') oder None."""
    return NORM.get(normname(name))


def stammdaten_zeile(name):
    """Zeile der Stammdaten „Profile“ für ein Normprofil: Wandstärke = Steg, Wandstärke max. = Flansch, Fläche aus der
    Tabelle (Gewicht je Meter); None ohne Normprofil."""
    n = daten(name)
    if n is None:
        return None
    return dict(profil_id=normname(name), form=n["form"], a=n["h"], b=n["b"], wand=n["tw"], wand_max=n["tf"],
                flaeche_manuell=n["flaeche"], bemerkung=_bemerkung(n))


def _bemerkung(n):
    if n.get("reihe") == "U-Stahl":
        return U_STAHL_BEMERKUNG.format("rundkantig" if n.get("rundkantig") else "scharfkantig")
    return KANT_BEMERKUNG if n.get("kant") else STANDARD_BEMERKUNG


def zuordnen(form, h, b, tw, tf, flaeche=None):
    """Name des passenden Normprofils oder None. Nur bei ausreichend genauer Übereinstimmung aller Maße (und der
    Fläche, wenn die Tabelle eine hat); bei mehreren Treffern der mit der kleinsten Abweichung."""
    best = None
    for name, n in NORM.items():
        if n["form"] != form:
            continue
        if form == "L-Profil":
            if n.get("kant"):   # Winkel mit Biegeradien (außen = innen + Dicke) sind immer Kantteile (Patrick 03.11.)
                continue
            ok = abs(max(h, b) - n["h"]) <= TOL_HB and abs(min(h, b) - n["b"]) <= TOL_HB and abs(tw - n["tw"]) <= TOL_T
        else:
            tol_t = TOL_T_GENEIGT if n["geneigt"] else TOL_T
            ok = (abs(h - n["h"]) <= TOL_HB and abs(b - n["b"]) <= TOL_HB and abs(tw - n["tw"]) <= tol_t
                  and abs(tf - n["tf"]) <= tol_t)
            if ok and flaeche and n["flaeche"] and not n.get("kant"):
                ok = abs(flaeche - n["flaeche"]) <= TOL_A * n["flaeche"]
            if not ok and n.get("haendler"):        # Händlermaße (Patrick 03.11.2026)
                hw, hf = n["haendler"]
                ok = (abs(h - n["h"]) <= TOL_HB and abs(b - n["b"]) <= TOL_HB and abs(tw - hw) <= tol_t
                      and abs(tf - hf) <= tol_t)
                if ok:
                    abw = abs(h - n["h"]) + abs(b - n["b"]) + abs(tw - hw) + abs(tf - hf)
                    if best is None or abw < best[0]:
                        best = (abw, name)
                    continue
        if ok:
            abw = abs(h - n["h"]) + abs(b - n["b"]) + abs(tw - n["tw"]) + abs(tf - n["tf"])
            if best is None or abw < best[0]:
                best = (abw, name)
    return best[1] if best else None


def name_aus_massen(form, h, b, tw):
    """Normbezeichnung ('IPE 200', 'HEB 160', 'UPN 100', 'T 50') aus Höhe, Breite und Stegdicke, wie sie in den
    Stammdaten stehen (ohne Flanschdicke), oder None. Patrick 22.10.2026: Träger mit ihrer richtigen Bezeichnung."""
    try:
        h, b, tw = float(h), float(b), float(tw)
    except (TypeError, ValueError):
        return None
    best = None
    for name, n in NORM.items():
        if n["form"] != form or form == "L-Profil":
            continue
        tol_t = TOL_T_GENEIGT if n["geneigt"] else TOL_T
        if abs(h - n["h"]) <= TOL_HB and abs(b - n["b"]) <= TOL_HB and abs(tw - n["tw"]) <= tol_t:
            abw = abs(h - n["h"]) + abs(b - n["b"]) + abs(tw - n["tw"])
            if best is None or abw < best[0]:
                best = (abw, name)
    return best[1] if best else None
