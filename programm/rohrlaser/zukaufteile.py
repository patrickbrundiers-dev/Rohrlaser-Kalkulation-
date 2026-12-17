"""Zukaufteile im STEP-Import einordnen und auflisten (CAD-Entwicklungsplan Paket 1, Patrick 12.11.2026).

Jedes Normteil bekommt Kategorie, Norm, Größe, Grund und Vertrauensstufe:
- sicher: bekannte Norm im Bauteilnamen (Tabelle NORMEN) oder an der Form gemessen (Kugel, Sechskant: step_drehfraes);
- wahrscheinlich: Begriff im Bauteilnamen (Schraube, washer, Niet …);
- Vorschlag: nur die Form passt (runde Scheibe mit Loch, kurzer Stift, Hülse, Niet mit Kopf). Ein Vorschlag ändert
  nichts: das Teil bleibt Fertigungsteil, bis er in der Liste „Zukaufteile“ angenommen wird.
Eine Norm wird nie erfunden: sie steht nur da, wenn sie im Namen steht. Die Größe kommt aus dem Namen (M12x40),
sonst aus der Messung und ist dann als gemessen bezeichnet. Halbzeug-Normen (EN 10219, DIN 2395 …) machen aus einem
Rohr kein Normteil.
"""
import re

SICHER, WAHRSCHEINLICH, VORSCHLAG = "sicher", "wahrscheinlich", "Vorschlag"

SCHRAUBE, MUTTER, SCHEIBE, RING, NIET, STIFT = "Schraube", "Mutter", "Scheibe", "Sicherungsring", "Niet", "Stift"
GEWINDE, HUELSE, LAGER, KUGEL, PASSFEDER, SONST = ("Gewindestange/-bolzen", "Hülse/Buchse", "Lager", "Kugel",
                                                   "Passfeder", "Normteil")
EINSATZ = "Gewindeeinsatz"        # Einpress-/Nietmutter, Gewindebuchse, Drahtgewindeeinsatz (Paket 5)
KOPFTEIL = "Schraube/Niet"      # nur aus der Form (Kopf mit Schaft): Schraube, Niet oder Bolzen mit Kopf
# A-2026-007 P5 (Kettenegge, Patrick 05.12.2026): Ketten samt Gliedern und Schäkeln, Hydraulik-/Pneumatikzylinder
KETTE, ZYLINDER = "Kette/Schäkel", "Hydraulik-/Pneumatikzylinder"
KATEGORIEN = (SCHRAUBE, MUTTER, EINSATZ, SCHEIBE, RING, NIET, KOPFTEIL, STIFT, GEWINDE, HUELSE, LAGER, KUGEL, PASSFEDER,
              KETTE, ZYLINDER, SONST)
GROSS_OK = (ZYLINDER,)    # Begriff gilt auch über KLEIN_BIS und als Rohr gemessen (Zylinderrohr, Kolbenstange)

# Bekannte Normen der Verbindungselemente: Nummer -> Kategorie. DIN und ISO haben getrennte Nummernkreise.
_DIN = {
    SCHRAUBE: (84, 85, 316, 404, 444, 478, 479, 480, 561, 564, 571, 580, 601, 603, 604, 605, 607, 608, 609, 912, 913,
               914, 915, 916, 931, 933, 960, 961, 963, 964, 965, 966, 6912, 6914, 6921, 7500, 7504, 7513, 7516, 7971,
               7972, 7973, 7976, 7981, 7982, 7983, 7984, 7985, 7991),
    MUTTER: (315, 439, 466, 467, 546, 555, 557, 562, 582, 917, 928, 929, 934, 935, 936, 937, 979, 980, 981, 982, 985,
             986, 1587, 1804, 1816, 6330, 6331, 6334, 6915, 6923, 6924, 6925, 6926, 6927),
    SCHEIBE: (125, 126, 127, 128, 137, 433, 434, 435, 436, 440, 1052, 2093, 6319, 6340, 6796, 6797, 6798, 6916, 6917,
              6918, 7349, 7989, 9021),
    RING: (471, 472, 983, 984, 6799, 7993),
    NIET: (124, 302, 660, 661, 662, 674, 7337, 7338, 7339, 7340, 7341),
    STIFT: (1, 7, 94, 258, 1433, 1434, 1435, 1436, 1443, 1444, 1469, 1470, 1471, 1472, 1473, 1474, 1475, 1476, 1477,
            1481, 6325, 7343, 7344, 7346, 7978, 7979, 11024),
    GEWINDE: (835, 938, 939, 940, 975, 976),
    LAGER: (615, 617, 625, 628, 630, 635, 711, 720, 1850),
    PASSFEDER: (6885, 6888),
    EINSATZ: (8140,),           # Drahtgewindeeinsätze
    KETTE: (82101,),            # Schäkel (Kettenegge 05.12.2026: Baugruppe „DIN_82101_Shackle“)
}
_ISO = {
    SCHRAUBE: (1207, 1479, 1481, 1482, 1483, 1580, 2009, 2010, 4014, 4016, 4017, 4018, 4026, 4027, 4028, 4029, 4762,
               7045, 7046, 7047, 7049, 7050, 7051, 7379, 7380, 8676, 8765, 10642, 14579, 14580, 14581, 14583, 14584,
               15480, 15481, 15482, 15483),
    MUTTER: (4032, 4033, 4034, 4035, 4036, 4161, 7040, 7042, 8673, 8674, 8675, 10511, 10512, 10513, 21670),
    SCHEIBE: (7089, 7090, 7091, 7092, 7093, 7094, 10673),
    NIET: (1051, 15977, 15978, 15979, 15980, 15981, 15982, 15983, 15984, 16582, 16583, 16584, 16585),
    STIFT: (1234, 2338, 2339, 2340, 2341, 8733, 8734, 8735, 8736, 8737, 8739, 8740, 8741, 8742, 8743, 8744, 8745,
            8746, 8747, 8748, 8750, 8751, 8752, 13337),
    LAGER: (3547, 4379),
    PASSFEDER: (2491, 3912),
}
NORMEN = {("DIN", n): k for k, liste in _DIN.items() for n in liste}
NORMEN.update({("ISO", n): k for k, liste in _ISO.items() for n in liste})

# Normen für Rohre, Profile, Bleche und Stahlsorten: kein Normteil (EN 10219 im Namen eines Rohrs)
_HALBZEUG_DIN = {59, 174, 175, 176, 177, 178, 1013, 1014, 1015, 1016, 1017, 1022, 1024, 1025, 1026, 1027, 1028, 1029,
                 1615, 1623, 1626, 1629, 1630, 1651, 2391, 2393, 2394, 2395, 2440, 2441, 2448, 2458, 2462, 2463, 11850,
                 17100, 17175, 17440, 17455, 17456, 17457, 17458, 59410, 59411}
_HALBZEUG_ISO = {657, 1127, 4019, 4200, 9445, 10799, 12633}

# Allgemeine Normen (Toleranzen, Zeichnung, Oberflächen, Schweißen, Schneiden, Ausführung): stehen oft im Bauteilnamen
# („Halter ISO 2768-mK“, „DIN EN ISO 9013“), beschreiben aber nie ein Kaufteil (A-2026-007 B02, Patrick 03.12.2026)
_ALLGEMEIN_ISO = {128, 129, 1101, 1302, 2553, 2768, 3834, 4063, 5457, 5459, 5817, 6947, 8015, 9013, 9606, 9692, 13715,
                  13920, 14731, 15607, 15609, 15614, 17637, 21920, 22553}
_ALLGEMEIN_DIN = {6, 15, 30, 406, 1302, 6930, 7168, 8580}
_ALLGEMEIN_EN = {1090, 1993, 15085}

_NORM = re.compile(r"(?<![A-Za-z])(DIN\s*EN\s*ISO|DIN\s*EN|DIN\s*ISO|EN\s*ISO|DIN|ISO|EN)[\s_\-]*(\d{1,5})(?!\d)",
                   re.IGNORECASE)
_GEWINDE = re.compile(r"(?<![A-Za-z0-9])M\s?(\d{1,2}(?:[.,]\d)?)((?:\s?[x×*]\s?\d{1,4}(?:[.,]\d{1,2})?){0,2})(?![0-9])",
                      re.IGNORECASE)
_MASS = re.compile(r"(?<![0-9A-Za-z.,])(\d{1,3}(?:[.,]\d{1,2})?(?:\s?[x×*]\s?\d{1,4}(?:[.,]\d{1,2})?){1,2})(?![0-9])")

# Begriffe im Bauteilnamen (deutsch und englisch), als eigenes Wort bzw. Wortende/-anfang wie angegeben
_BEGRIFFE = (
    (EINSATZ, r"(?:ein)?nietmuttern?|blindnietmuttern?|einpressmuttern?|einpressbolzen|einschraubbuchsen?|"
              r"gewindeeins(?:ä|ae)tze?|gewindebuchsen?|helicoils?|rivet\s?nuts?|rivnuts?|press\s?nuts?|"
              r"clinch\s?nuts?|self\s?clinching\s?nuts?|threaded\s?inserts?"),
    (NIET, r"blindniet\w*|\w*niet(?:e|en|mutter)?|rivets?|blind\s?rivets?|pop\s?rivets?"),
    (MUTTER, r"\w*mutter|\w*muttern|(?:hex\s?|lock\s?|flange\s?|weld\s?|wing\s?)?nuts?"),
    (RING, r"sicherungsring\w*|seegerring\w*|sprengring\w*|circlips?|retaining\s?rings?|snap\s?rings?"),
    (SCHEIBE, r"(?:unterleg|beileg|karosserie|feder|spann|zahn|f(?:ä|ae)cher|sicherungs|keil|pass|u-|u)?scheiben?|"
              r"federring\w*|tellerfeder\w*|(?:flat\s?|plain\s?|spring\s?|lock\s?)?washers?"),
    (GEWINDE, r"gewindestangen?|gewindebolzen|gewindestifte?|stehbolzen|threaded\s?rods?|studs?|set\s?screws?|"
              r"grub\s?screws?|"
              # Algorithmus 3.0 (16.12.2026): spanisch/französisch/italienisch, z. B. „Esparrago1“ in 0003-400-001
              r"esp(?:a|á)rragos?\d*|varillas?\s?roscadas?|tiges?\s?filet(?:é|e)es?|barras?\s?filettat[ae]"),
    (SCHRAUBE, r"\w*schrauben?|(?:hex\s?|cap\s?|socket\s?|machine\s?)?screws?|bolts?"),
    (STIFT, r"(?:zylinder|pass|kegel|kerb|spann|scher)?stifte?|spannh(?:ü|ue)lsen?|splinte?|dowels?|dowel\s?pins?|"
            r"(?:spring\s?|roll\s?|cotter\s?|split\s?|taper\s?)?pins?|zawleczk\w*"),
    (HUELSE, r"(?:distanz|abstands)?h(?:ü|ue)lsen?|distanz(?:rohr|st(?:ü|ue)ck)\w*|(?:gleit|lager|bund)?buchsen?|"
             r"spacers?|sleeves?|bush(?:es|ing|ings)?|tulej\w*"),
    (LAGER, r"(?:kugel|rillenkugel|rollen|nadel|gleit|pendel|gelenk|flansch|steh)lager|bearings?"),
    (KUGEL, r"kugel|kugeln|balls?"),
    (PASSFEDER, r"passfedern?|feather\s?keys?|parallel\s?keys?"),
    # A-2026-007 P5: deutsch, englisch und polnisch (Kettenegge: ogniwo łańcucha, szekla, siłownik, tłoczysko)
    # „chain guard“, „Kette Schutzblech“, „chain harrow“ sind gefertigte Teile/Maschinen, keine Kette (Codex #825):
    # Kette/chain gefolgt von einem Wort für Schutz, Rad, Spanner, Gehäuse, Rahmen, Egge usw. zählt nicht.
    (KETTE, r"(?:ketten?|chains?)(?![\s_\-]+(?:guards?|covers?|cases?|housings?|boxe?s?|tension\w*|wheels?|"
            r"sprockets?|gears?|drives?|harrows?|plates?|brackets?|rails?|guides?|frames?|sections?|"
            r"schutz\w*|r(?:ä|ae)der|rad|spann\w*|kasten|geh(?:ä|ae)use|abdeck\w*|egge\w*|halter\w*|"
            r"blech\w*|f(?:ü|ue)hrung\w*|rahmen|antrieb\w*|schiene\w*)(?![A-Za-zÄÖÜäöüß]))|"
            r"kettenglied\w*|rundstahlketten?|sch(?:ä|ae)kel\w*|chain\s?links?|shackles?|"
            r"łańcuch\w*|ogniw\w*|szekl\w*"),
    (ZYLINDER, r"(?:hydraulik|pneumatik|arbeits|druckluft)zylinder\w*|gasdruckfedern?|kolbenstangen?|"
               r"(?:hydraulic\s?|pneumatic\s?|air\s?)cylinders?|gas\s?springs?|piston\s?rods?|siłownik\w*|tłoczysk\w*"),
)
_WORT = [(k, re.compile(r"(?<![0-9A-Za-zÄÖÜäöüß])(?:" + muster + r")(?![A-Za-zÄÖÜäöüß])", re.IGNORECASE))
         for k, muster in _BEGRIFFE]

# Wälzlager an der Bezeichnung im Bauteilnamen (Patrick 01.12.2026: sicher erkannte Normteile nicht messen; in einer
# Baugruppe mit 870 Körpern kosteten Lagerringe, Dichtscheiben und Gehäuse die halbe Messzeit). Sicher nur mit einem
# eindeutigen Merkmal: Reihen-Nummer MIT Nachsetzzeichen der Abdichtung/Lagerluft (6204 ZZ, 6303-2RSH, 6205 2RS1),
# Gehäuselager (UCFL204, UCP 205) oder der Katalogname von INA/FAG bzw. SKF (inafag_16008_…). Eine nackte Nummer
# (6204) ist keine Lagerbezeichnung.
_LAGER_NACH = r"(?:2RS[A-Z0-9]{0,2}|2Z[A-Z]?|ZZ[A-Z]?|RS[A-Z0-9]{0,2}|DDU|LLU|LLB|2RZ)"
_LAGER = (
    re.compile(r"(?<![0-9A-Za-z])((?:6[0-4]|16|62[23]|63[0-3]|7[0-3]|3[0-3]|1[23]|2[23])\d{2,3})[\s_\-]?"
               + _LAGER_NACH + r"(?![0-9A-Za-z])", re.IGNORECASE),
    re.compile(r"(?<![0-9A-Za-z])(UC(?:P|F|FL|FC|T|PA|FB|FA|HA)?[\s_\-]?2\d{2})(?![0-9])", re.IGNORECASE),
    re.compile(r"(?<![0-9A-Za-z])(?:inafag|skf)_([0-9A-Za-z\-]{3,20})(?=_)", re.IGNORECASE),
)


def lagerbezeichnung(name):
    """Bezeichnung eines Wälzlagers im Bauteilnamen ('6303-2RSH', 'UCFL204', '16008'), sonst ''."""
    for muster in _LAGER:
        t = muster.search(name or "")
        if t:
            return t.group(0).strip(" _-") if muster is _LAGER[0] else t.group(1).upper()
    return ""


def sicher_laut_name(name, pfad=""):
    """(Grund, Kategorie), wenn der Bauteilname das Teil sicher als Normteil ausweist: bekannte Norm eines
    Verbindungselements, Lagerbezeichnung oder Kette/Schäkel (Begriff); sonst die übergeordnete Baugruppe im pfad
    (baugruppe_normteil, A-2026-007 P5); sonst (None, None). Solche Teile misst das Messprogramm nicht
    (step_geometrie.normteil_laut_name)."""
    ntext, nkat = norm(name or "")
    if nkat:
        return f"Norm {ntext} im Bauteilnamen", nkat
    lager = lagerbezeichnung(name)
    if lager:
        return f"Lagerbezeichnung {lager} im Bauteilnamen", LAGER
    wkat, wort = begriff(name)
    if wkat == KETTE:
        return f"Begriff „{wort}“ im Bauteilnamen", KETTE
    bg = baugruppe_normteil(pfad)
    return (bg[2], bg[0]) if bg else (None, None)


def baugruppe_normteil(pfad):
    """Übergeordnete Baugruppe eines Körpers, die selbst ein Normteil ist (Schäkel „DIN_82101_Shackle“, Kette
    „łańcuch 10x35“, Hydraulikzylinder): (Kategorie, Name der Baugruppe, Grund) oder None. pfad wie im Messprogramm
    („Wurzel/…/Baugruppe/Körper“); die Wurzel (ganze Datei) und der Körper selbst zählen nicht. Nur eine bekannte Norm
    oder ein Begriff Kette/Zylinder macht die Baugruppe zum Normteil (A-2026-007 P5, Patrick 05.12.2026)."""
    teile = [t for t in str(pfad or "").split("/") if t.strip()]
    for bg in reversed(teile[1:-1]):
        ntext, nkat = norm(bg)
        if nkat:
            return nkat, bg, f"Teil der Baugruppe „{bg}“ (Norm {ntext})"
        wkat, wort = begriff(bg)
        if wkat in (KETTE, ZYLINDER):
            return wkat, bg, f"Teil der Baugruppe „{bg}“ (Begriff „{wort}“)"
    return None


KEIN_ROHR = (None, "", "Drehteil", "Frästeil", "Rundstahl", "Vierkantstahl", "Flachstahl", "Blech")
# A-2026-007 P1c (E2): Normteil laut Name nur ohne Messung, wenn die Form passt; Kategorien runder Teile
FORM_RUND = ("Schraube", "Stift", "Niet", "Scheibe", "Lager", "Gewindestange/-bolzen", "Gewindeeinsatz")
FORM_PASST_NICHT = "Form passt nicht"      # Hinweis des Messprogramms (step_geometrie.normteil_laut_name)
NUR_HUELLE = "nur Hüllmaß übernommen"   # Lager laut Name, nicht rund: Hüllmaß statt voller Messung (Alg. 4.0 R2b)
KLEIN_BIS = 150.0           # Begriff im Namen gilt als Zukaufteil, wenn das Teil höchstens so groß ist (mm)
SCHEIBE_D_MAX = 60.0        # Vorschlag Scheibe: runde Scheibe mit einem Loch in der Mitte bis Ø
SCHEIBE_DICKE_MAX = 6.0
STIFT_D_MAX = 16.0          # Vorschlag Stift: glatter Rundstahl bis Ø und bis Länge
STIFT_L_MAX = 120.0
HUELSE_D_MAX = 40.0         # Vorschlag Hülse/Buchse: kurzes dickwandiges Rohr bis Ø
NIET_D_MAX = 20.0           # Vorschlag Niet/Bolzen mit Kopf: Kopf bis Ø


def _z(m, feld):
    try:
        return float(m.get(feld) or 0)
    except (TypeError, ValueError):
        return 0.0


def _mm(x):
    return f"{float(x):.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _art(roh):
    """Nummernkreis einer Normangabe: der innerste zählt (DIN EN ISO 9013 = ISO 9013, DIN EN 10219 = EN 10219;
    A-2026-007 B01: „DIN EN 10219“ galt als DIN 10219 und machte ein Rohr zum Normteil)."""
    r = re.sub(r"\s+", " ", roh.upper())
    return "ISO" if "ISO" in r else "EN" if "EN" in r else "DIN"


def normen(name):
    """Normangaben im Namen: Liste (Text wie im Namen, Nummernkreis DIN/ISO/EN, Nummer)."""
    return [(re.sub(r"[\s_\-]+", " ", f"{a.upper()} {n}").replace("DINEN", "DIN EN").replace("ENISO", "EN ISO")
             .replace("DINISO", "DIN ISO"), _art(a), int(n)) for a, n in _NORM.findall(name or "")]


def _halbzeug(a, n):
    return (a == "EN" and 10000 <= n <= 10399) or (a == "DIN" and n in _HALBZEUG_DIN) or \
        (a == "ISO" and n in _HALBZEUG_ISO)


def _allgemein(a, n):
    return (a == "ISO" and n in _ALLGEMEIN_ISO) or (a == "DIN" and n in _ALLGEMEIN_DIN) or \
        (a == "EN" and n in _ALLGEMEIN_EN)


def keine_teilenorm(name):
    """Der Name nennt Normen, aber nur Halbzeug- (EN 10219, DIN 2395 …) oder allgemeine Normen (ISO 2768, DIN EN ISO
    9013 …), keine eines Verbindungselements: der Begriff DIN/ISO/EN macht daraus kein Normteil."""
    gefunden = normen(name)
    if not gefunden or any((a, n) in NORMEN for _, a, n in gefunden):
        return False
    return all(_halbzeug(a, n) or _allgemein(a, n) for _, a, n in gefunden)


def halbzeug_norm(name):
    """Der Name nennt nur Normen für Rohre, Profile, Bleche oder Stahlsorten (EN 10xxx, DIN 2395 …), keine eines
    Verbindungselements: der Begriff DIN/ISO/EN macht daraus kein Normteil."""
    gefunden = normen(name)
    if not gefunden or any((a, n) in NORMEN for _, a, n in gefunden):
        return False
    return all(_halbzeug(a, n) for _, a, n in gefunden)


def norm(name):
    """(Normtext, Kategorie) der ersten bekannten Norm im Namen, sonst (erste Normangabe, None) bzw. (None, None)."""
    gefunden = normen(name)
    for text, a, n in gefunden:
        if (a, n) in NORMEN:
            return text, NORMEN[(a, n)]
    for text, a, n in gefunden:
        if not _halbzeug(a, n) and not _allgemein(a, n):
            return text, None
    return None, None


def begriff(name):
    """(Kategorie, gefundenes Wort) des ersten Begriffs im Namen, sonst (None, None)."""
    ohne = _NORM.sub(" ", name or "").replace("_", " ")
    for k, muster in _WORT:
        t = muster.search(ohne)
        if t:
            return k, t.group(0)
    return None, None


def groesse_im_namen(name):
    """Größe aus dem Namen: Gewinde (M12x40) bzw. Maße (13x24x2,5) hinter der Norm; sonst ''."""
    ohne = _NORM.sub(" ", name or "")
    t = _GEWINDE.search(ohne)
    if t:
        rest = re.sub(r"\s", "", t.group(2)).replace("×", "x").replace("*", "x")
        return f"M{t.group(1)}{rest}"
    t = _MASS.search(ohne)
    return re.sub(r"\s", "", t.group(1)).replace("×", "x").replace("*", "x") if t else ""


def _groesste(m):
    return max(_z(m, "laenge"), _z(m, "abm_a"), _z(m, "abm_b"))


def _daten(m):
    from . import drehfraes
    return drehfraes.daten(m) or {}


def groesse_gemessen(m, kategorie=None):
    """Größe aus der Messung als Text ('Ø24x2,5, Bohrung Ø13'); '' wenn nichts gemessen ist."""
    d = _daten(m)
    if d.get("durchmesser"):
        innen = f"/Ø{_mm(d['innen'])}" if d.get("innen") else ""
        return f"Ø{_mm(d['durchmesser'])}{innen}x{_mm(d.get('laenge') or 0)}"
    form = m.get("profilform")
    if form == "Blech" and _z(m, "abm_a"):
        loch = str(m.get("bohrungen") or "").split(":")[0]
        rund = abs(_z(m, "abm_a") - _z(m, "abm_b")) <= 0.02 * _z(m, "abm_a")
        text = (f"Ø{_mm(_z(m, 'abm_a'))}" if rund else f"{_mm(_z(m, 'abm_a'))}x{_mm(_z(m, 'abm_b'))}") \
            + f"x{_mm(_z(m, 'wandstaerke'))}"
        try:
            return text + (f", Bohrung Ø{_mm(float(loch))}" if loch and m.get("innen_konturen") in (1, "1") else "")
        except ValueError:
            return text
    if form == "Rundstahl" and _z(m, "abm_a"):
        return f"Ø{_mm(_z(m, 'abm_a'))}x{_mm(_z(m, 'laenge'))}"
    if form == "Rundrohr" and _z(m, "abm_a"):
        return f"Ø{_mm(_z(m, 'abm_a'))}x{_mm(_z(m, 'wandstaerke'))}x{_mm(_z(m, 'laenge'))}"
    return ""


def aus_form(m):
    """Vorschlag nur aus der Form: (Kategorie, Grund) oder None. Nie mehr als ein Vorschlag (ein Stift und ein
    Rundstahl-Abschnitt sehen gleich aus)."""
    if m.get("fehler"):
        return None
    form, d = m.get("profilform"), _daten(m)
    a, b, lg = _z(m, "abm_a"), _z(m, "abm_b"), _z(m, "laenge")
    if form == "Blech" and a and abs(a - b) <= 0.02 * a and a <= SCHEIBE_D_MAX and \
            0 < _z(m, "wandstaerke") <= SCHEIBE_DICKE_MAX and str(m.get("innen_konturen")) == "1" and \
            str(m.get("konturen")) == "2" and str(m.get("n_flaechen")) == "4":
        return SCHEIBE, f"runde Scheibe Ø{_mm(a)}x{_mm(_z(m, 'wandstaerke'))} mit einem Loch in der Mitte"
    if form == "Rundstahl" and 0 < a <= STIFT_D_MAX and 0 < lg <= STIFT_L_MAX and str(m.get("konturen") or "0") == "0":
        return STIFT, f"glatter Rundstahl Ø{_mm(a)}x{_mm(lg)}"
    if d.get("art") == "Drehteil" and not d.get("normteil"):
        dm, innen, aussen = float(d.get("durchmesser") or 0), float(d.get("innen") or 0), d.get("durchmesser_liste") or []
        if d.get("nur_abmessung") and innen and dm <= HUELSE_D_MAX:
            return HUELSE, f"kurzes dickwandiges Rohr Ø{_mm(dm)}/Ø{_mm(innen)}x{_mm(d.get('laenge') or 0)}"
        if len(aussen) == 2 and 0 < dm <= NIET_D_MAX and not d.get("zusatz"):
            kopf = next((x for x in (d.get("kennwerte") or {}).get("aussen") or () if abs(x["d"] - dm) < 1e-6), None)
            if kopf and kopf["l"] <= 0.6 * dm and float(d.get("laenge") or 0) > kopf["l"]:
                text = f"Kopf Ø{_mm(dm)}x{_mm(kopf['l'])} mit Schaft Ø{_mm(min(aussen))}"
                if innen:
                    return NIET, text + f", hohl Ø{_mm(innen)} (Blindniet?)"
                return KOPFTEIL, text + " (Schraube, Niet oder Bolzen mit Kopf)"
    return None


_FORM_KATEGORIE = {"Kugel": KUGEL, "Mutter": MUTTER, "Schraube/Mutter mit Sechskant": SCHRAUBE,
                   "Schraube/Gewindestange mit Mutter": GEWINDE, "Gewindebolzen": GEWINDE}


def einordnen(m):
    """Einordnung eines Körpers als Zukaufteil: dict(kategorie, norm, groesse, groesse_quelle, grund, vertrauen)
    oder None (kein Hinweis auf ein Zukaufteil). Reihenfolge: bekannte Norm im Namen, an der Form gemessenes Normteil,
    Begriff im Namen, Vorschlag aus der Form."""
    if m.get("fehler"):
        return None
    name = str(m.get("bauteil") or "")
    ntext, nkat = norm(name)
    wkat, wort = begriff(name)
    gname = groesse_im_namen(name) if (nkat or wkat or ntext) else ""
    gemessen = groesse_gemessen(m)
    groesse, quelle = (gname, "Name") if gname else (gemessen, "gemessen") if gemessen else ("", "")
    geo = _daten(m).get("normteil")
    passt_nicht = FORM_PASST_NICHT in str(m.get("hinweise") or "")    # E2: Name sagt Normteil, Form nicht
    aber = f", aber {FORM_PASST_NICHT} (voll gemessen)" if passt_nicht else ""
    if nkat:
        return dict(kategorie=nkat, norm=ntext, groesse=groesse, groesse_quelle=quelle,
                    vertrauen=VORSCHLAG if passt_nicht else SICHER, grund=f"Norm {ntext} im Bauteilnamen" + aber)
    lager = lagerbezeichnung(name)
    if lager:
        return dict(kategorie=LAGER, norm=ntext or "", groesse=lager, groesse_quelle="Name",
                    vertrauen=VORSCHLAG if passt_nicht else SICHER,
                    grund=f"Lagerbezeichnung {lager} im Bauteilnamen" + (aber or (
                        f", nicht rund: {NUR_HUELLE}" if NUR_HUELLE in str(m.get("hinweise") or "") else "")))
    bg = baugruppe_normteil(m.get("pfad"))
    if bg and not passt_nicht:
        # Rohr/Profil oder großes Teil in einer „Ketten“-Baugruppe (chain harrow section) nur als Vorschlag
        frei = bg[0] in GROSS_OK or norm(bg[1])[1]
        rohr = m.get("profilform") not in KEIN_ROHR and not frei
        gross = not frei and _groesste(m) > KLEIN_BIS and m.get("profilform") not in ("Drehteil", "Frästeil")
        aber = ", aber als Rohr/Profil gemessen" if rohr else f", aber größer als {_mm(KLEIN_BIS)} mm" if gross else ""
        return dict(kategorie=bg[0], norm=ntext or "", groesse=groesse, groesse_quelle=quelle,
                    vertrauen=VORSCHLAG if aber else SICHER if norm(bg[1])[1] else WAHRSCHEINLICH, grund=bg[2] + aber)
    if geo:     # A-2026-007 B06: die Form allein ist nicht sicher (Sechskant-Distanzstück ≠ Mutter); bleibt
        #         Normteil wie bisher (Patrick 07.11.2026), sicher erst mit Katalogtreffer (normteil_abgleich)
        return dict(kategorie=_FORM_KATEGORIE.get(geo, SONST), norm=ntext or "", groesse=groesse,
                    groesse_quelle=quelle, vertrauen=WAHRSCHEINLICH, form=True,
                    grund=f"an der Form erkannt ({geo}), ohne Norm und Größe")
    if wkat:
        # ein Rohr oder Profil, das „Hülse“ heißt, ist ein Rohrlaserteil: nur Vorschlag; ebenso ein großes Teil
        klein = _groesste(m) <= KLEIN_BIS or m.get("profilform") in ("Drehteil", "Frästeil") or wkat in GROSS_OK
        # offenes Sonderprofil (kein Rohrlaserprofil, oft „mehrere Teile verschmolzen“: Splint, Buchse) zählt bei
        # kleinen Teilen nicht als Rohr (A-2026-007 P5, Kettenegge)
        rohr = m.get("profilform") not in KEIN_ROHR and wkat not in GROSS_OK and not (
            m.get("profilform") == "offenes Sonderprofil" and _groesste(m) <= KLEIN_BIS)
        aber = ", aber als Rohr/Profil gemessen" if rohr else "" if klein else f", aber größer als {_mm(KLEIN_BIS)} mm"
        return dict(kategorie=wkat, norm=ntext or "", groesse=groesse, groesse_quelle=quelle,
                    vertrauen=VORSCHLAG if aber else WAHRSCHEINLICH,
                    grund=f"Begriff „{wort}“ im Bauteilnamen" + aber)
    if ntext and not keine_teilenorm(name):
        return dict(kategorie=SONST, norm=ntext, groesse=groesse, groesse_quelle=quelle, vertrauen=WAHRSCHEINLICH,
                    grund=f"Norm {ntext} im Bauteilnamen (Kategorie nicht bekannt)")
    f = aus_form(m)
    if f:
        return dict(kategorie=f[0], norm="", groesse=gemessen, groesse_quelle="gemessen", vertrauen=VORSCHLAG,
                    grund=f"nur nach der Form: {f[1]}")
    return None


def bezeichnung(m, info=None):
    """Bezeichnung eines aus der Form angenommenen Zukaufteils für Angebot und Preisliste ('Scheibe Ø24 × 2,5,
    Bohrung Ø13'); steht ein Begriff oder eine Norm im Namen, bleibt der Name aus dem CAD."""
    info = info or einordnen(m) or {}
    name = re.sub(r"(?::\d+|<\d+>)$", "", str(m.get("bauteil") or "").strip())
    if name and (info.get("norm") or begriff(name)[0]):
        return name
    return " ".join(x for x in (info.get("kategorie") or SONST, info.get("groesse") or groesse_gemessen(m)) if x)


def status(m, gewaehlt):
    """Status in der Liste: 'ins Angebot' (angehakt), 'nicht übernommen', 'Vorschlag' (noch Fertigungsteil)."""
    if not m.get("_normteil"):
        return "Vorschlag"
    return "ins Angebot" if gewaehlt else "nicht übernommen"


def annehmen(m, info=None):
    """Vorschlag annehmen: das Teil wird Zukaufteil (Normteil) mit Kategorie und Bezeichnung; bleibt beim
    Kundenwechsel erhalten (_zukauf_hand)."""
    info = info or m.get("_zukaufteil") or einordnen(m) or dict(kategorie=SONST)
    m.pop("_fertigung_hand", None)
    m["_normteil"] = m["_zukauf_hand"] = info["kategorie"]
    m["_normteil_bezeichnung"] = bezeichnung(m, info)
    grund = (info.get("grund") or "").replace("; von Hand bestätigt", "")
    am = m.get("_zukauf_gelernt_am")
    m["_zukaufteil"] = dict(info, vertrauen=SICHER, grund=grund + (f"; wie am {am} von Hand bestätigt" if am else
                                                                   "; von Hand bestätigt"))
    return m


def nur_als_zukauf_gemessen(m):
    """Normteil laut Bauteilname nur als Zukaufteil gemessen (Messprogramm, normteil_laut_name seit 0.9.447): ohne
    Rohr-/Blechmessung, als Fertigungsteil erst nach dem Messen mit allen Teilen (Einstellung „Normteile erkennen“
    aus)."""
    return bool(re.fullmatch(r"(Norm|Lagerbezeichnung) .+ im Bauteilnamen|Begriff „.+“ im Bauteilnamen|"
                             r"Teil der Baugruppe „.+“ \((Norm|Begriff) .+\)", str(m.get("art_grund") or "")))


def kann_fertigung(m, nachmessen=False):
    """Kann das Teil von Hand wieder Fertigungsteil werden? Von Hand angenommen immer; sonst ein Normteil, das voll
    gemessen ist; mit nachmessen (Prüfdialog kann den Körper neu messen, A-2026-007 P1c/B04) auch ein nur als
    Zukaufteil gemessenes Normteil laut Name, dessen STEP-Datei bekannt ist."""
    return bool(m.get("_zukauf_hand") or m.get("_normteil") and (
        not nur_als_zukauf_gemessen(m) or nachmessen and m.get("_pfad") and m.get("_nachgemessen") is None))


def ablehnen(m):
    """Zukaufteil wieder Fertigungsteil: von Hand angenommen (Vorschlag wie vorher) bzw. ein voll gemessenes
    Normteil (Begriff, Norm oder Form; bleibt so, bis es wieder angenommen wird: _fertigung_hand). Ein nur als
    Zukaufteil gemessenes Normteil bleibt (es fehlen die Rohr-/Blechmaße)."""
    if m.get("_zukauf_hand"):
        for k in ("_normteil", "_zukauf_hand", "_normteil_bezeichnung", "_zukauf_gelernt_am"):
            m.pop(k, None)
        m["_fertigung_hand"] = True
        anwenden(m)
    elif kann_fertigung(m):
        m.pop("_zukauf_gelernt_am", None)
        m["_fertigung_hand"] = True
        anwenden(m)
    return m


def anwenden(m, eingebaut=True):
    """Einordnung in den Messwert schreiben (_zukaufteil). Ist das Teil noch kein Normteil (Begriff der eigenen
    Liste, Form), macht eine sichere oder wahrscheinliche Einordnung eines daraus (_normteil = Kategorie); mit
    eingebaut=False (Einstellung step_zukauf_begriffe aus) bleibt es beim Vorschlag. Ergebnis: True = Normteil."""
    if m.get("_zukauf_hand"):
        m["_normteil"] = m["_zukauf_hand"]
        return True
    info = einordnen(m)
    if m.get("_fertigung_hand") and not nur_als_zukauf_gemessen(m):     # von Hand Fertigungsteil (N6)
        m.pop("_normteil", None)
        m.pop("_normteil_bezeichnung", None)
        if info is None:
            m.pop("_zukaufteil", None)
        else:
            am = m.get("_zukauf_gelernt_am")
            m["_zukaufteil"] = dict(info, vertrauen=VORSCHLAG, grund=info["grund"] + (
                f"; wie am {am} von Hand als Fertigungsteil gewählt" if am else "; von Hand als Fertigungsteil gewählt"))
        return False
    if m.get("_normteil") and (info is None or info["vertrauen"] == VORSCHLAG):
        # Begriff der eigenen Liste (Einstellungen, Importprofil) ohne bekannte Norm oder eingebauten Begriff
        info = dict(info or dict(kategorie=SONST, norm="", groesse=groesse_gemessen(m), groesse_quelle="gemessen"),
                    vertrauen=WAHRSCHEINLICH, grund=f"Begriff „{m['_normteil']}“ aus der Normteil-Liste")
    if info is None:
        m.pop("_zukaufteil", None)
        return False
    if not m.get("_normteil") and info["vertrauen"] != VORSCHLAG:
        if eingebaut:
            m["_normteil"] = info["kategorie"]
        else:
            info = dict(info, vertrauen=VORSCHLAG, grund=info["grund"] + " (eingebaute Erkennung ist ausgeschaltet)")
    m["_zukaufteil"] = info
    return bool(m.get("_normteil"))


def hinweis(m):
    """Text für die Hinweis-Spalte des Prüfdialogs oder ''."""
    info = m.get("_zukaufteil")
    if not info:
        return ""
    teile = [info["kategorie"]] + [x for x in (info.get("norm"), info.get("groesse")) if x]
    if info["vertrauen"] == VORSCHLAG:
        return (f"Könnte ein Zukaufteil sein ({' '.join(teile)}; {info['grund']}): bleibt Fertigungsteil, annehmen "
                "über „Zukaufteile …“")
    return f"Zukaufteil {' '.join(teile)} ({info['vertrauen']}: {info['grund']})"


def liste(messwerte, gruppen=None, gewaehlt=None):
    """Zeilen der Zukaufteil-Liste: je Gruppe gleicher Teile dict(indizes, datei, bezeichnung, kategorie, norm,
    groesse, groesse_quelle, anzahl, grund, vertrauen, status). gruppen: Listen von Indizes gleicher Teile (ohne:
    jedes Teil einzeln); gewaehlt(i) -> angehakt."""
    gruppen = gruppen if gruppen is not None else [[i] for i in range(len(messwerte))]
    out = []
    for g in gruppen:
        m = messwerte[g[0]]
        info = m.get("_zukaufteil")
        if not info or m.get("fehler"):
            continue
        an = bool(gewaehlt(g[0])) if gewaehlt else m.get("_uebernehmen") is True
        if m.get("_normteil"):
            from .step import normteil_name
            name = normteil_name(m)
        else:
            name = bezeichnung(m, info)
        out.append(dict(indizes=list(g), datei=m.get("datei"), bezeichnung=name, kategorie=info["kategorie"],
                        norm=info.get("norm") or "", groesse=info.get("groesse") or "",
                        groesse_quelle=info.get("groesse_quelle") or "", anzahl=len(g), grund=info["grund"],
                        vertrauen=info["vertrauen"], status=status(m, an)))
    out.sort(key=lambda z: (KATEGORIEN.index(z["kategorie"]), z["bezeichnung"].casefold()))
    return out


# ------------------------------------------------------------------ Lernen (N6, Master-Prompt Patrick 21.11.2026)
GELERNT = "step_zukauf_gelernt"     # Einstellung {lern_schluessel: [Entscheidung, Kategorie, Datum]}, alle Kunden
GELERNT_MAX = 5000
ZUKAUF, FERTIGUNG = "Zukaufteil", "Fertigungsteil"


def _name_kern(name):
    """Bauteilname ohne Instanz-Zusatz (:3, <2>), Leerraum vereinheitlicht, ohne Groß/klein."""
    return " ".join(re.sub(r"(?::\d+|<\d+>)$", "", str(name or "").strip()).split()).casefold()


def lern_schluessel(m):
    """Bauteilname und Geometrie-Fingerabdruck (step.art_schluessel: Hüllmaße, Volumen, Flächen, Kanten): eine
    Entscheidung gilt nur für dasselbe Teil, nie für ein geometrisch anderes mit gleichem Namen. '' ohne beides."""
    from .step import lern_kennung
    g, n = lern_kennung(m), _name_kern(m.get("bauteil"))
    return f"{g}#{n}" if g and n else ""


def lern_schluessel_alt(m):
    """Schlüssel des Altbestands (bis 0.9.634: alter art_schluessel + Name) zum Weiterlesen."""
    from .step import art_schluessel
    g, n = art_schluessel(m), _name_kern(m.get("bauteil"))
    return f"{g}#{n}" if g and n else ""


def gelernt_anwenden(m, gelernt):
    """Gemerkte Entscheidung auf ein Teil anwenden (vor anwenden): Zukaufteil wie von Hand angenommen,
    Fertigungsteil wie von Hand abgelehnt; mit Datum im Grund. Ergebnis: Entscheidung oder ''."""
    if m.get("_zukauf_hand") or m.get("_fertigung_hand") or m.get("fehler"):
        return ""
    e = next((gelernt[s] for s in dict.fromkeys((lern_schluessel(m), lern_schluessel_alt(m)))
              if s and s in (gelernt or {})), None)
    if not isinstance(e, (list, tuple)) or not e or e[0] not in (ZUKAUF, FERTIGUNG):
        return ""
    m["_zukauf_gelernt_am"] = str(e[2]) if len(e) > 2 and e[2] else ""
    if len(e) > 3 and e[3] and m["_zukauf_gelernt_am"]:      # A-2026-007 P4: je Kunde, freigegeben, Altbestand
        m["_zukauf_gelernt_am"] = (m["_zukauf_gelernt_am"] + f" ({e[3]})").strip()
    if e[0] == ZUKAUF:
        m["_zukauf_hand"] = (e[1] if len(e) > 1 and e[1] in KATEGORIEN else None) or \
            (einordnen(m) or {}).get("kategorie") or SONST
        annehmen(m, dict(einordnen(m) or dict(norm="", groesse=groesse_gemessen(m), groesse_quelle="gemessen",
                                                   grund="Bauteilname und Geometrie wie zuvor"),
                         kategorie=m["_zukauf_hand"]))
    elif not nur_als_zukauf_gemessen(m):
        m["_fertigung_hand"] = True
    else:
        m.pop("_zukauf_gelernt_am", None)
        return ""
    return e[0]


def entscheidungen(messwerte, vorher=None):
    """Von Hand getroffene Entscheidungen zum Merken {lern_schluessel: (Entscheidung, Kategorie)}; vorher = die
    gemerkten (unverändert Übernommenes nicht neu merken, damit das Datum der Entscheidung bleibt)."""
    out = {}
    for m in messwerte:
        schl = lern_schluessel(m)
        if not schl or m.get("fehler"):
            continue
        if m.get("_zukauf_hand"):
            neu = (ZUKAUF, m["_zukauf_hand"])
        elif m.get("_fertigung_hand") and not m.get("_normteil"):
            neu = (FERTIGUNG, "")
        else:
            continue
        alt = (vorher or {}).get(schl)
        if isinstance(alt, (list, tuple)) and tuple(alt[:2]) == neu:
            continue
        out[schl] = neu
    return out


def merken(gelernt, neu, heute=None):
    """Neue Entscheidungen zu den gemerkten (neueste zuletzt, höchstens GELERNT_MAX), je [Entscheidung, Kategorie,
    Datum 'TT.MM.JJJJ']."""
    import datetime
    tag = (heute or datetime.date.today()).strftime("%d.%m.%Y")
    out = dict(gelernt or {})
    for k, (e, kat) in (neu or {}).items():
        out.pop(k, None)
        out[k] = [e, kat or "", tag]
    return dict(list(out.items())[-GELERNT_MAX:])


# ------------------------------------------------------------------ Aufteilung (N7, Master-Prompt Patrick 21.11.2026)
AUFTEILUNG = ("Rohrlaser-Teile", "Bleche/Kantteile (Zukauf)", "Dreh-/Frästeile (Zukauf)", "Normteile/Zukaufteile",
              "ungeklärt (Vorschlag)")


def aufteilung(messwerte):
    """Teile (Stück der Körper) je Bereich der Kalkulation: Rohrlaser-Teile (Rohr/Profil), Bleche/Kantteile und
    Dreh-/Frästeile (Zukaufartikel), Normteile/Zukaufteile, ungeklärt = Fertigungsteil mit Zukauf-Vorschlag (bleibt in
    der Fertigung, bis er angenommen wird). Ohne nicht lesbare Teile. Ergebnis {Bereich: Anzahl} (nur Bereiche > 0,
    in der Reihenfolge AUFTEILUNG)."""
    from .step import ART_BLECH, ART_DREHFRAES, art_gruppe
    n = dict.fromkeys(AUFTEILUNG, 0)
    for m in messwerte:
        if m.get("fehler") or m.get("_knick_von") or m.get("_import_befund"):
            continue
        if m.get("_normteil"):
            k = AUFTEILUNG[3]
        elif (m.get("_zukaufteil") or {}).get("vertrauen") == VORSCHLAG:
            k = AUFTEILUNG[4]
        else:
            k = {ART_BLECH: AUFTEILUNG[1], ART_DREHFRAES: AUFTEILUNG[2]}.get(art_gruppe(m), AUFTEILUNG[0])
        n[k] += 1
    return {k: v for k, v in n.items() if v}
