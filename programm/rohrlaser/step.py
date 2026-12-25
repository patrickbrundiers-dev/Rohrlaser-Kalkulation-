"""STEP-Import: Messung mit STEP-Import.exe (bzw. step_messung/step_messen.py) und Übernahme in das Angebot.

Die Messung läuft als eigener Prozess: OpenCascade bleibt aus dem Programm heraus, und ein Absturz bei
einer defekten Datei trifft nur die Messung. Die Übernahme der Messwerte: Profilabgleich ±0,15 mm,
Gewinde-Vorschlag, Konturklassen, Protokoll.
"""
import datetime
import json
import math
import re
import importlib.util
import sys
from pathlib import Path

from . import anbau, biegerohr, bohrbild, endkontur, form_erkennung, naht, ovalprofile, rechnen, rp_profile, \
    step_pruefung, vieleckprofile, virtuell

# Dateien, die der STEP-Import liest: STEP und IGES (Patrick 05.11.2026 „Iges import einbauen“)
# TUBX (TRUMPF TubeCAM, 20.11.2026) und BLM ArTube/BPF (24.11.2026) wie STEP
# TRUMPF-LST (24.11.2026) aus dem programmierten Schneidweg; Laserzeit und Sollanzahl über trumpf_programm.PROGRAMMDATEN
CAD_ENDUNGEN = (".step", ".stp", ".igs", ".iges", ".tubx", ".artube", ".bpf", ".lst")
# ZIP-Archive mit CAD-Dateien (Importengine 20.11.2026, cad_import.py): werden entpackt, Herstellerformate gemeldet
CAD_FILTER = ("STEP, IGES, TUBX, LST, BLM (ARTUBE/BPF) und ZIP (*.step *.stp *.igs *.iges *.tubx *.lst *.artube *.bpf "
              "*.zip *.STEP *.STP *.IGS *.IGES *.TUBX *.LST *.ARTUBE *.BPF *.ZIP)")
CAD_FILTER_ANDERE = ("Andere CAD-Formate, werden gemeldet (*.sldprt *.sldasm *.catpart *.catproduct *.ipt *.iam "
                     "*.prt *.x_t *.x_b *.SLDPRT *.SLDASM *.CATPart *.CATProduct *.IPT *.IAM *.PRT *.X_T *.X_B)")
TOL_MASS = 0.15         # mm: Profil aus den Stammdaten passt zur Messung (Einstellung step_tol_profil)
KERNLOCH = [("M3", 2.5), ("M4", 3.3), ("M5", 4.2), ("M6", 5.0), ("M8", 6.8), ("M10", 8.5),
            ("M12", 10.2), ("M14", 12.0), ("M16", 14.0), ("M20", 17.5)]
PROTOKOLL = ["Zeitpunkt", "Datei", "Körper", "Profilform", "Abm. A [mm]", "Abm. B [mm]", "Wandstärke [mm]",
             "Querschnitt [mm²]", "Länge [mm]", "Schneidweg ohne Gravur [mm]", "Einstiche",
             "Anfangsschnitt gerade", "Anfangsschnitt [mm]", "Endschnitt gerade", "Endschnitt [mm]",
             "Innenkonturen [mm]", "Innenkonturen [Stk]", "Gravur [mm]", "Gravur [Stk]", "Bohrungen",
             "Gewinde-Vorschlag", "Kontur klein [Stk]", "Kontur klein [mm]", "Kontur mittel [Stk]",
             "Kontur mittel [mm]", "Kontur groß [Stk]", "Kontur groß [mm]", "Profil-ID", "Pos.", "Hinweise"]


def messprogramm(programmordner):
    """Befehl für die Messung (Liste für subprocess) oder None, wenn keine Messung verfügbar ist."""
    exe = Path(programmordner) / "STEP-Import" / "STEP-Import.exe"
    if exe.is_file():
        return [str(exe)]
    if not getattr(sys, "frozen", False):
        skript = Path(__file__).resolve().parents[1] / "step_messung" / "step_messen.py"
        if skript.is_file() and importlib.util.find_spec("OCP") is not None:
            return [sys.executable, str(skript)]
    return None


def step_dateien(pfade):
    """STEP- und IGES-Dateien aus Dateien, Ordnern (samt Unterordnern) und ZIP-Archiven (entpackt, cad_import),
    sortiert und ohne doppelte."""
    from . import cad_import
    out, gesehen, zips = [], set(), []
    for p in map(Path, pfade):
        kandidaten = sorted(x for x in p.rglob("*") if x.is_file()) if p.is_dir() else [p]
        for x in kandidaten:
            if x.suffix.lower() == ".zip":
                zips.append(x)
            elif x.suffix.lower() in CAD_ENDUNGEN and x not in gesehen:
                gesehen.add(x)
                out.append(x)

    def _kennung(x):
        try:
            return x.name.lower(), x.stat().st_size
        except OSError:
            return x.name.lower(), -1
    # ZIP-Inhalte zuletzt; schon daneben ausgepackt (Anfrage aus Mail/Ordner): gleiche Datei nicht noch einmal
    vorhanden = {_kennung(x) for x in out}
    for z in zips:
        for x in cad_import.entpacken(z):
            if x.suffix.lower() in CAD_ENDUNGEN and x not in gesehen and _kennung(x) not in vorhanden:
                gesehen.add(x)
                vorhanden.add(_kennung(x))
                out.append(x)
    doppelt = cad_import.blm_doppelte(out)      # BPF neben seiner ARTUBE, LST neben ihrer TUBX: nur einmal messen
    _programme_merken(out)
    return [x for x in out if x not in doppelt]


def _programme_merken(dateien):
    """Laserzeit und Werte der TRUMPF-LST (auch der LST neben einer TUBX) für das Übernehmen merken
    (trumpf_programm.PROGRAMMDATEN → positionen.step_merkmale['programm'])."""
    from . import trumpf_programm
    for x in dateien:
        x = Path(x)
        try:
            if x.suffix.lower() == ".lst":
                trumpf_programm.programm_merken(x)
            elif x.suffix.lower() == ".tubx":
                lst = next((q for q in x.parent.glob("*") if q.suffix.lower() == ".lst"
                            and q.stem.lower() == x.stem.lower()), None)
                if lst is not None:
                    trumpf_programm.programm_merken(lst, auch=(x.stem,))
        except OSError:
            continue


GROSS_AB_MB = 100          # Performance-Update 5a: ab dieser Dateigröße vor der Messung Dauer und Speicher nennen
SEK_JE_MB, SPEICHER_JE_MB = 2.5, 40     # gemessen 25.10.2026: 32 MB (1.000 Bohrungen) 60–78 s, 1,1–1,2 GB


def grosse_dateien(dateien):
    """Hinweistext für STEP-Dateien ab GROSS_AB_MB (Dauer und Arbeitsspeicher der Messung geschätzt) oder None."""
    gross = []
    for d in dateien or ():
        try:
            mb = Path(d).stat().st_size / 1e6
        except OSError:
            continue
        if mb >= GROSS_AB_MB:
            gross.append((Path(d).name, mb))
    if not gross:
        return None
    mb = max(m for _, m in gross)
    minuten = max(1, round(sum(m for _, m in gross) * SEK_JE_MB / 60))
    gb = mb * SPEICHER_JE_MB / 1000
    namen = ", ".join(f"{n} ({m:.0f} MB)" for n, m in gross[:3]) + (" …" if len(gross) > 3 else "")
    # R8 (Patrick 07.11.2026): keine Rückfrage mehr, der Text steht in der Fortschrittsanzeige (mit „Abbrechen“)
    return (f"Große STEP-Datei: {namen} – etwa {minuten} min, etwa {gb:.0f} GB Arbeitsspeicher (geschätzt aus der "
            "Dateigröße)")


def step_kandidaten(pfade):
    """Schnelle Vorprüfung beim Darüberziehen (ohne Suche in Ordnern): True, wenn eine STEP-Datei oder ein Ordner
    dabei ist. Ob ein Ordner STEP-Dateien enthält, zeigt erst step_dateien() nach dem Ablegen."""
    from . import cad_import
    return any(cad_import.kandidat(p) for p in pfade)


def lies_messwerte(pfad):
    """Textdatei der Messung (UTF-8, Tabulator, Kopfzeile) als Liste von dicts."""
    zeilen = Path(pfad).read_text(encoding="utf-8").splitlines()
    if not zeilen:
        return []
    kopf = zeilen[0].split("\t")
    return [dict(zip(kopf, z.split("\t") + [""] * (len(kopf) - len(z.split("\t"))))) for z in zeilen[1:] if z]


def struktur_anhaengen(messwerte, json_pfad):
    """Baugruppenstruktur und Nahtkandidaten je Datei aus dem JSON-Ergebnis der Messung (ab STEP-JSON 1.13 bzw.
    1.14) an die Messwerte hängen (Schlüssel '_struktur', None = keine Baugruppe; '_nahtkandidaten', Liste);
    Spalten bauteil/pfad/knoten stehen schon in den Messwerten."""
    import json
    try:
        daten = json.loads(Path(json_pfad).read_text(encoding="utf-8"))
        je_datei = {d.get("datei"): d for d in daten.get("dateien", [])}
    except (OSError, ValueError, AttributeError):
        je_datei = {}
    for m in messwerte:
        d = je_datei.get(m.get("datei")) or {}
        m["_struktur"] = d.get("struktur")
        m["_nahtkandidaten"] = d.get("nahtkandidaten") or []
        m["_ohne_naht"] = d.get("ohne_naht") or []
    return messwerte


def lade_netze(messwerte, ordner):
    """Dreiecksnetze der Messung (Spalte 'netz' = JSON-Datei im Ordner) als komprimierte Bytes an die Messwerte
    hängen (Schlüssel '_netz'); fehlt die Datei (ältere STEP-Import.exe), bleibt das Teil ohne 3D-Ansicht."""
    import zlib
    for m in messwerte:
        datei = Path(ordner) / m["netz"] if m.get("netz") else None
        if datei and datei.is_file():
            m["_netz"] = zlib.compress(datei.read_bytes(), 6)
    return messwerte


def netz_mit_lagen(messwerte, gruppe):
    """Netz der Position aus gleichen Körpern (gruppe = Indizes in messwerte, der erste ist das Muster): dazu
    'lagen' = Einbaulage jedes gleichen Körpers derselben Datei und 'koerper' = ihre Körpernummern, damit der
    Baugruppen-Editor die ganze Baugruppe in 3D zeigt und Nahtgruppen ihren Teilen zuordnet (D1). Ergebnis: gepackte
    Bytes wie '_netz'."""
    from .netz_daten import entpacken, packen
    from .lage_abgleich import passende_lage
    m0 = messwerte[gruppe[0]]
    netz = entpacken(m0["_netz"])
    if not netz:
        return m0["_netz"]
    netz = netz_der_art(dict(m0, _netz=netz))      # Blech/Kantteil blau wie im Prüfdialog
    lagen, koerper = [], []
    for j in gruppe:
        m = messwerte[j]
        if m.get("datei") != m0.get("datei"):
            continue
        lage = netz.get("lage")
        if j != gruppe[0] and m.get("_netz"):
            # eigene Lage des Körpers, passend zum Netz des ersten gemacht (gedreht/gewendet eingebaut, z. B.
            # gegenüberliegende Gehrungsseite eines Rahmens: sonst gespiegelt in 3D und STEP-Export)
            eigen = entpacken(m["_netz"]) or {}
            lage = passende_lage(netz, eigen)[0] if eigen.get("p") else eigen.get("lage")
        if lage and len(lage) == 9:
            lagen.append(lage)
        if m.get("koerper") not in (None, ""):
            koerper.append(str(m["koerper"]))
    if len(lagen) > 1:
        netz["lagen"] = lagen
    if koerper:
        netz["koerper"] = koerper
    if m0.get("_pfad"):         # Mutter-STEP: der STEP-Export vergleicht seine Körper damit (step_vergleich)
        netz["mutter"] = str(m0["_pfad"])
    return packen(netz)


def mit_mutter(netz, pfad):
    """Gepacktes Netz mit dem Pfad der Mutter-STEP (Prüfung im STEP-Export, step_vergleich)."""
    from .netz_daten import entpacken, packen
    n = entpacken(netz) if pfad else None
    if not n:
        return netz
    n["mutter"] = str(pfad)
    return packen(n)


def _z(m, name):
    try:
        return float(m.get(name) or 0)
    except ValueError:
        return 0.0


def _paare(text):
    out = []
    for teil in (text or "").split("|"):
        if ":" in teil:
            a, b = teil.split(":", 1)
            out.append((float(a), float(b)))
    return out


def dez(x):
    return f"{x:g}".replace(".", ",")


def bohrungen_text(text):
    return "; ".join(f"{int(n)}xØ{dez(d)}" for d, n in _paare(text))


def gewinde_vorschlag(text, gewinde):
    """'4xM6; 2xM8' für die Bohrungen der Messung, deren Ø zum Kernloch (oder Kern-Ø D1, enger, bohrbild.gewinde_neu)
    eines Gewindes passt."""
    out = []
    for d, n in _paare(text):
        g = bohrbild.gewinde_neu(d, gewinde)
        if g:
            out.append(f"{int(n)}x{g}")
    return "; ".join(out)


def gehrungen(m):
    """Ebene schräge Enden aus der Konturliste der Messung als Felder a_ende/b_ende (JSON {winkel, richtung});
    ohne Richtung (ältere STEP-Import.exe) oder bei geraden und komplexen Enden leer."""
    try:
        liste = json.loads(m.get("konturen_liste") or "[]")
    except (TypeError, ValueError):
        liste = []
    out = {}
    for d in liste if isinstance(liste, list) else ():
        feld = {"Ende A": "a_ende", "Ende B": "b_ende"}.get(d.get("art")) if isinstance(d, dict) else None
        if feld and d.get("form") in ("Gehrung", "Schrägschnitt zweiachsig") and d.get("richtung") is not None \
                and d.get("gehrung"):
            out[feld] = naht.ende_text(d["gehrung"], d["richtung"])
    return out


SEITE_KASTEN = {"0°": "oben", "90°": "vorne", "180°": "unten", "270°": "hinten"}


def _versatz_quer(d, seite, breit, schmal):
    """Versatz einer Kontur quer auf ihrer Seite (Quadrat-/Rechteckrohr) ab Seitenmitte [mm], + in Richtung
    steigender Umfangsposition. Aus dem Umfangswinkel: auf der ebenen Seite ist der Versatz = Abstand der Seite von
    der Rohrmitte × tan(Winkel zur Seitenmitte), unabhängig von den Eckradien (die Umfangsposition u enthält die
    Bögen der Ecken und lag bei gerundeten Rohren um einige mm daneben). Ohne Winkel aus u (scharfkantig)."""
    mitte_w = {"oben": 0, "vorne": 90, "unten": 180, "hinten": 270}[seite]
    if d.get("winkel") is not None:
        dw = (float(d["winkel"]) - mitte_w + 180) % 360 - 180
        if abs(dw) >= 89:
            return None
        abstand = schmal / 2 if seite in ("oben", "unten") else breit / 2
        return abstand * math.tan(math.radians(dw))
    if d.get("u") is None:
        return None
    mitte = {"oben": 0.0, "vorne": (breit + schmal) / 2, "unten": breit + schmal, "hinten": 1.5 * (breit + schmal)}
    umfang = 2 * (breit + schmal)
    return (float(d["u"]) - mitte[seite] + umfang / 2) % umfang - umfang / 2


def kandidaten_3d(m):
    """Was die Messung für die 3D-Schnittbearbeitung anbietet: (Gehrungen an den Enden, schräge Bohrungen ab 0,5°)
    als Anzahl. Fasen zählen nur, wenn sie durch die ganze Wand gehen (Patrick 25.11.2026: dann als 3D-Schnitt mit
    3D-Bearbeitung; sonst wie 22.10.2026: in 3D in der Praxis nicht sauber, nicht gelasert)."""
    try:
        liste = json.loads(m.get("konturen_liste") or "[]")
    except (TypeError, ValueError):
        return 0, 0
    gehr = bohr = 0
    for d in liste if isinstance(liste, list) else ():
        if not isinstance(d, dict):
            continue
        if d.get("art") in ("Ende A", "Ende B") and d.get("form") in ("Gehrung", "Schrägschnitt zweiachsig") \
                and d.get("gehrung") and nicht_senkrecht(d):
            gehr += 1
        elif d.get("art") in ("Ende A", "Ende B") and fase_3d(d):
            gehr += 1
        elif d.get("art") == "Bohrung" and d.get("durchgehend") and float(d.get("schraeg") or 0) >= SCHRAEG_3D:
            bohr += 1
    return gehr, bohr


def vergleich_wie_step(rechner):
    """Eingaben für die 3D-Gegenprobe: schräge Konturen, die ohne 3D an der Innenkante mit 90° geschnitten werden
    (bewusst anders als die STEP, Patrick 25.11.2026), mit dem Umriss der STEP und 3D wie konstruiert; sonst
    unverändert."""
    if not isinstance(rechner, dict) or not any(z_.get("umriss_step") for z_ in rechner.get("konturen") or ()):
        return rechner
    kont = [dict(z_, umriss=z_["umriss_step"], umriss_innen=z_["umriss"], d3=True) if z_.get("umriss_step") else z_
            for z_ in rechner["konturen"]]
    return dict(rechner, konturen=kont, d3=True)


def sonder_3d(m):
    """Anzahl Sonderkonturen mit schräger Schnittfläche (gemessen 'schwenk' ab 0,5°) und gemessenem Rand auf der
    Innenwand: mit 3D-Bearbeitung als 3D-Schnitt wie in der STEP (Patrick 25.11.2026)."""
    try:
        liste = json.loads(m.get("konturen_liste") or "[]")
    except (TypeError, ValueError):
        return 0
    return sum(1 for d in liste if isinstance(liste, list) and isinstance(d, dict) and d.get("art") != "Bohrung"
               and d.get("durchgehend") and d.get("umriss_innen") and nicht_senkrecht(d))


def fase_3d(d):
    """Fase am Ende (Messung), die durch die ganze Wand geht und deshalb mit 3D-Bearbeitung als 3D-Schnitt gerechnet
    wird (Patrick 25.11.2026); Ende aus konturen_liste."""
    return bool(d.get("fase")) and d.get("fase_ganze_wand") is True and float(d.get("fase_winkel") or 0) >= SCHRAEG_3D


SCHRAEG_3D = 0.5        # Grad, wie step_geometrie.SCHRAEG_3D und SCHWENK_3D
SCHRAEG_LAGE = 0.5      # Grad: Langloch/Rechteck so weit schräg zur Achse -> Sonderkontur mit Umriss


def nicht_senkrecht(d):
    """Schnittfläche eines Endes bzw. einer Kontur steht nicht senkrecht zur Rohroberfläche (STEP-JSON 1.10
    'schwenk' ab 0,5°) und ist damit eine 3D-Bearbeitung (Patrick 23.10.2026). Ältere Messungen ohne 'schwenk':
    True (wie vorher)."""
    w = d.get("schwenk")
    return w is None or float(w) >= SCHRAEG_3D


def schraege_konturen(m):
    """Anzahl Innenkonturen (außer Bohrungen) und komplexer Enden, deren Schnittfläche nicht senkrecht zur
    Rohroberfläche steht (gemessen, 'schwenk' ab 0,5°). Sie werden nur gemeldet („3D prüfen“), nicht in 3D gerechnet."""
    try:
        liste = json.loads(m.get("konturen_liste") or "[]")
    except (TypeError, ValueError):
        return 0
    n = 0
    for d in liste if isinstance(liste, list) else ():
        if not isinstance(d, dict) or d.get("schwenk") is None or not nicht_senkrecht(d):
            continue
        if d.get("art") in ("Ende A", "Ende B"):
            n += d.get("form") not in ("Gehrung", "Schrägschnitt zweiachsig")
        elif d.get("durchgehend"):
            n += 1
    return n


OFFEN = ("U-Profil", "C-Profil", "L-Profil", "Flachstahl", "I-/H-Träger", "T-Profil")


def _umfang_versatz(form, breit, schmal, a_):
    """Abwicklung der Skizze (skizze.Querschnitt) gegen die Umfangsposition u der Messung: s = u + Versatz;
    Umfang der Skizze. Rundrohr ab 315°, Kastenprofil ab der linken Kante der Breitseite oben (ohne Eckradien,
    gerundete Rohre über umfang_skizze)."""
    if form == "Rundrohr":
        u = math.pi * a_
        return u / 8, u
    return breit / 2, 2 * (breit + schmal)


KASTEN_MESS = ("Quadratrohr", "Rechteckrohr", ovalprofile.FLACHOVAL)   # Lage am Umfang wie ein Kastenprofil


def kasten_radius(m, breit, schmal):
    """Außenradius der Ecken eines Quadrat-/Rechteckrohrs aus dem gemessenen Umfang der Außenkontur
    (kontur_umfang = 2 (B + H) − (8 − 2π) r), oder None ohne Messung."""
    u = _z(m, "kontur_umfang")
    if u <= 0 or breit <= 0:
        return None
    r = (2 * (breit + schmal) - u) / (8 - 2 * math.pi)
    return round(min(max(r, 0.0), min(breit, schmal) / 2), 2)


FASE_FLAECHE_TOL = 5e-4      # Querschnitt mit Fasen: Fläche so genau (relativ), mit Radien mindestens 3 × ungenauer


def kasten_fase(m, breit, schmal, wand):
    """Fase [mm] der Ecken eines Quadrat-/Rechteckrohrs mit 45°-Fasen statt Radien (Längsfasen, Prüfteil REF08;
    Update-Plan 24.12.2026 Paket 3.2), oder None. Aus dem gemessenen Umfang der Außenkontur (2 (B + H) − (8 − 4√2) f)
    und geprüft an der Querschnittsfläche: Achteck außen minus Achteck innen (Fase innen f − (2 − √2) · Wand, Wand
    parallel) trifft die gemessene Fläche auf FASE_FLAECHE_TOL, das Rohr mit Eckradius gleichen Umfangs (innen
    Radius − Wand) deutlich schlechter. Gefaste Ecken werden nicht geschnitten: der Preis bleibt (Schnittlänge der
    Enden wie gemessen), nur Skizze und 3D zeigen die Fasen."""
    u, fl = _z(m, "kontur_umfang"), _z(m, "flaeche")
    if u <= 0 or fl <= 0 or breit <= 0 or schmal <= 0 or wand <= 0 or 2 * wand >= schmal:
        return None
    f = (2 * (breit + schmal) - u) / (8 - 4 * math.sqrt(2))
    if not 0.5 <= f <= schmal / 4:
        return None
    fi = max(0.0, f - (2 - math.sqrt(2)) * wand)
    acht = breit * schmal - 2 * f * f - ((breit - 2 * wand) * (schmal - 2 * wand) - 2 * fi * fi)
    r = (2 * (breit + schmal) - u) / (8 - 2 * math.pi)
    rund = breit * schmal - (4 - math.pi) * r * r - ((breit - 2 * wand) * (schmal - 2 * wand)
                                                       - (4 - math.pi) * max(0.0, r - wand) ** 2)
    fehler_acht, fehler_rund = abs(acht - fl) / fl, abs(rund - fl) / fl
    return round(f, 2) if fehler_acht <= FASE_FLAECHE_TOL and fehler_rund >= 3 * max(fehler_acht, 1e-5) else None


def umfang_skizze(form, breit, schmal, a_, r=0.0):
    """(Abbildung u -> s, Umfang der Skizze): Umfangsposition u der Messung (auf der Außenkontur, Kastenprofil mit
    den Bögen der Eckradien r, ab der Mitte der Breitseite oben) als Stelle s der scharfkantigen Abwicklung der
    Skizze. Genau die Umkehrung der 3D-Ansicht (rohr3d: Punkt der Skizze -> nächster Punkt der gerundeten
    Außenkontur): gerade Stücke 1:1, ein Bogen mit Winkel ψ ab seinem Anfang liegt r · tan ψ hinter dem Anfang
    des Eckbereichs (r vor der Ecke der Skizze), ab 45° symmetrisch von der anderen Seite."""
    versatz, umfang = _umfang_versatz(form, breit, schmal, a_)
    if form == "Rundrohr" or not r or r <= 0:
        return (lambda u: (float(u) + versatz) % umfang), umfang
    bogen = math.pi * r / 2
    # gerade Stücke der Messung ab der Mitte oben, nach jedem (außer dem letzten) der Bogen einer Ecke
    gerade = [breit / 2 - r, schmal - 2 * r, breit - 2 * r, schmal - 2 * r, breit / 2 - r]
    ecken_s = [breit, breit + schmal, 2 * breit + schmal, umfang]       # Ecken der Skizze ab der linken Kante oben
    u_umfang = sum(gerade) + 4 * bogen

    def s_von(u):
        u = float(u) % u_umfang
        s = versatz                 # Mitte oben
        for i, g in enumerate(gerade):
            if u <= g or i == 4:
                return (s + min(u, g)) % umfang
            u -= g
            s += g
            if u <= bogen:          # im Bogen der Ecke i
                psi = u / r
                ecke = ecken_s[i]
                return (ecke - r + r * math.tan(psi) if psi < math.pi / 4
                        else ecke + r - r * math.tan(math.pi / 2 - psi)) % umfang
            u -= bogen
            s = ecken_s[i] + r
        return s % umfang
    return s_von, umfang


def _kasten_seite(s, breit, schmal):
    """Stelle s der Abwicklung (Kastenprofil) -> (Seite, Versatz quer ab Seitenmitte)."""
    s0 = 0.0
    for seite, w in (("oben", breit), ("vorne", schmal), ("unten", breit), ("hinten", schmal)):
        if s < s0 + w or seite == "hinten":
            return seite, round(min(max(s - s0, 0.0), w) - w / 2, 2)
        s0 += w
    return "oben", 0.0


def _huelle_seite(winkel, breit, schmal):
    """Vieleckrohr (Q2): Richtung der Konturmitte (Winkel um die Achse, 0° oben, 90° vorne wie beim Rundrohr) auf
    das Hüllrechteck der Skizze -> (Seite, Versatz quer ab Seitenmitte). Nur die Lage in Skizze/Abwicklung; Länge
    und 3D bleiben wie die STEP."""
    w = math.radians(float(winkel))
    du, dv = math.sin(w), math.cos(w)
    t = min(breit / 2 / abs(du) if abs(du) > 1e-12 else math.inf, schmal / 2 / abs(dv) if abs(dv) > 1e-12 else math.inf)
    u, v = du * t, dv * t
    if abs(abs(v) - schmal / 2) <= 1e-9:
        return ("oben", round(u, 2)) if v > 0 else ("unten", round(-u, 2))
    return ("vorne", round(-v, 2)) if u > 0 else ("hinten", round(v, 2))


def _dicht_rund(um, rund):
    """Umriss [[u, z]] an schrägen Kanten fein unterteilt (je 0,5 mm), damit sie nach der Abbildung auf die
    scharfkantige Skizze auch über den Bögen der Ecken der Messung folgen."""
    if not rund:
        return [[float(u), float(z)] for u, z in um]
    out = []
    for i, (u, z) in enumerate(um):
        u1, z1 = um[(i + 1) % len(um)]
        u, z, u1, z1 = float(u), float(z), float(u1), float(z1)
        out.append([u, z])
        if abs(u1 - u) > 0.01 and abs(z1 - z) > 0.01:
            n = min(400, int(math.hypot(u1 - u, z1 - z) / 0.5))
            out += [[u + (u1 - u) * k / n, z + (z1 - z) * k / n] for k in range(1, n)]
    return out


def _umriss_relativ(d, s_von=None, umfang=None, rund=False, u_umfang=None):
    """Umriss der Messung [[u, z]] als [[dx längs, ds am Umfang]] um die Mitte (z, u) der Kontur, oder None.
    s_von (umfang_skizze): ds in der scharfkantigen Abwicklung der Skizze (Kastenprofil mit Eckradien)."""
    um = d.get("umriss")
    if not um or d.get("u") is None or d.get("z") is None or len(um) < 3:
        return None
    u0, z0 = float(d["u"]), float(d["z"])
    if s_von is None:
        return [[round(float(z) - z0, 2), round(float(u) - u0, 2)] for u, z in um]
    s0 = s_von(u0)
    us = [float(u) for u, _ in um]
    rundum = u_umfang is not None and max(us) - min(us) >= u_umfang - 0.5
    out, vorher = [], None
    for u, z in _dicht_rund(um, rund):
        ds = (s_von(u) - s0 + umfang / 2) % umfang - umfang / 2
        if rundum and vorher is not None:   # umlaufende Gravur fortlaufend, sonst Sprung bei ± halbem Umfang
            ds += umfang * round((vorher - ds) / umfang)
        vorher = ds
        out.append([round(z - z0, 2), round(ds, 2)])
    return out


def _ende_umriss(d, ende_b, laenge, s_von, umfang, schritt=0.05, ausflug=None, u_umfang=None, rundum=False,
                 offen=False):
    """Umriss eines komplexen Endes der Messung als [[s, Abstand vom Ende]] für die Abwicklung der Skizze und das 3D:
    Kanten des gemessenen Umrisses fein abgetastet, je Stelle s (Raster schritt mm) der kleinste Abstand (die
    äußerste Kante des Teils), gerade Stücke zusammengefasst (Abweichung unter 0,01 mm); None ohne Umriss.
    s_von: umfang_skizze. Der gemessene Zug läuft einmal um das Rohr (u fortlaufend): der Rücksprung vom letzten
    zum ersten Punkt ist keine Kante (sonst lag eine Gehrung oder Ausklinkung als gerades Ende im Editor), nur die
    kurze Lücke dazwischen (u_umfang: Umfang der gemessenen Außenkontur).
    Läuft der Schnitt vom Ende aus ins Teil hinein und wieder zurück (z. B. Schlitz, der in die Gehrung mündet),
    lässt sich das nicht als ein Abstand je Stelle zeigen: solche Ausflüge (mehr als AUSFLUG_TOL hinter der
    äußersten Kante) kommen als Züge [(u, z)] der Messung, geschlossen über die äußerste Kante, in die Liste
    ausflug (Sonderkontur am Ende, step.rechner_eingaben).
    rundum: der Umfang ist geschlossen (Flachstahl): ein Sprung über s = 0 / s = Umfang ist ein kurzes Stück über
    die Stelle 0, nicht der Weg einmal quer über die Abwicklung zurück.
    offen: offener Querschnitt (L, U, C): die Stelle s = Umfang ist das andere Schenkelende, nicht wieder s = 0 – sonst
    bekam die Schenkelspitze bei s = 0 den Abstand des gegenüberliegenden Schenkelendes (Zacke im Editor, bis 28 mm;
    Messreihe 10.11.2026, Winkel 50x50x4 mit Ausklinkung, gespiegeltes Teil)."""
    um = d.get("umriss")
    if not um or len(um) < 3 or umfang <= 0:
        return None
    n = max(1, int(round(umfang / schritt)))
    feld, hoch, zug, laeufe, ecken = {}, {}, [], [], []

    def stelle(u):
        j = int(round(s_von(u) / umfang * n))
        return min(max(j, 0), n - 1) if offen else j % n
    pts = [None if p is None else (float(p[0]), float(p[1])) for p in um]
    getrennt = None in pts                  # Läufe offener Profile (None dazwischen): nur innerhalb verbinden
    for i, p in enumerate(pts):
        q = pts[(i + 1) % len(pts)]
        if p is None or q is None or getrennt and i == len(pts) - 1:
            if p is not None and (q is None or getrennt):
                abst = max((laenge - p[1]) if ende_b else p[1], 0.0)
                j = stelle(p[0])
                feld[j] = min(feld.get(j, abst), abst)
                hoch[j] = max(hoch.get(j, abst), abst)
                laeufe.append(zug + [(j, abst, p[0], p[1])])
                zug = []
            continue
        (u0, z0), (u1, z1) = p, q
        if rundum and abs(u1 - u0) > umfang / 2:
            u1 += round((u0 - u1) / umfang) * umfang
        elif i == len(pts) - 1 and abs(u1 - u0) > umfang / 2:     # vom Ende zum Anfang einmal rundum: kurze Lücke
            if not u_umfang:
                continue
            u1 += round((u0 - u1) / u_umfang) * u_umfang
        k_n = max(1, min(40000, int(max(abs(u1 - u0), abs(z1 - z0)) / schritt * 2) + 1))
        ecken.append((i, u0, max((laenge - z0) if ende_b else z0, 0.0)))
        for k in range(k_n + (i == len(pts) - 1)):
            u, z = u0 + (u1 - u0) * k / k_n, z0 + (z1 - z0) * k / k_n
            abst = max((laenge - z) if ende_b else z, 0.0)
            j = stelle(u)
            feld[j] = min(feld.get(j, abst), abst)
            hoch[j] = max(hoch.get(j, abst), abst)
            zug.append((j, abst, u, z))
    js = sorted(feld)
    if len(js) < 3:
        return None
    # Spitze ins Teil hinein (z. B. Grund einer V-Kerbe): der kleinste Abstand der Rasterstelle lag bis Flanke ×
    # schritt / 2 davor (Zahnende QR 40x2: 9,93 statt 10, Konturen-Matrix J3, 16.12.2026) – die Ecke der Messung gilt
    spitze = {}
    for m_, (i, u, a) in enumerate(ecken):
        vor, nach = ecken[m_ - 1], ecken[(m_ + 1) % len(ecken)]
        if vor[0] != (i - 1) % len(pts) or nach[0] != (i + 1) % len(pts) or not (a > vor[2] and a > nach[2]):
            continue
        j, rest = stelle(u), s_von(u) / umfang * n
        if j in feld and hoch[j] - feld[j] < 0.2 and a <= hoch[j] + 1e-9:
            spitze[j] = ((rest - round(rest)) * umfang / n, a)
    pk = []
    for i, j in enumerate(js):              # senkrechte Kante in der Rasterstelle: Stufe genau bei s, nicht schräg
        s_ = j * umfang / n
        links, rechts = feld[js[i - 1]], feld[js[(i + 1) % len(js)]]
        werte = (feld[j], hoch[j])
        v0, v1 = (min(werte, key=lambda v: abs(v - x)) for x in (links, rechts))
        spanne = hoch[j] - feld[j]          # senkrecht: die Nachbarn liegen je auf einem Ende der Spanne
        if spanne > 0.2 and abs(v0 - v1) > 0.2 and abs(v0 - links) < spanne / 4 and abs(v1 - rechts) < spanne / 4 \
                and 0 < i < len(js) - 1:
            pk += [(s_ - 1e-3, v0), (s_ + 1e-3, v1)]
        elif j in spitze:
            pk.append((s_ + spitze[j][0], spitze[j][1]))
        else:
            pk.append((s_, feld[j]))
    if ausflug is not None:
        for lf in laeufe or [zug]:
            ausflug += _ausfluege(lf, feld, ring=not laeufe)
    behalten, stapel = {0, len(pk) - 1}, [(0, len(pk) - 1)]
    while stapel:                           # Douglas-Peucker: gerade Stücke (unter 0,01 mm) zusammenfassen
        i0, i1 = stapel.pop()
        (s0, a0), (s1, a1) = pk[i0], pk[i1]
        weit, k = 0.01, None
        for j in range(i0 + 1, i1):
            d = abs(a0 + (a1 - a0) * (pk[j][0] - s0) / (s1 - s0) - pk[j][1])
            if d > weit:
                weit, k = d, j
        if k is not None:
            behalten.add(k)
            stapel += [(i0, k), (k, i1)]
    return [[round(pk[i][0], 3), round(pk[i][1], 2)] for i in sorted(behalten)]


AUSFLUG_TOL = 0.2       # mm hinter der äußersten Kante: ab da läuft der Schnitt ins Teil (Ausflug)
AUSFLUG_BREITE = 0.12   # mm am Umfang mindestens (senkrechte Kanten einer Ausklinkung sind kein Ausflug; bis
#                         0.9.237 0,5 mm – eine Bohrung halb über das Ende mit 0,4 mm Hinterschnitt fiel weg)
MUENDUNG_RAND = 0.05    # mm: Mündung so viel breiter, damit die senkrechte Stufe des Endumrisses sicher darin liegt


def _ausfluege(zug, feld, ring=True):
    """Ausflüge des Zugs [(Rasterstelle j, Abstand, u, z)] hinter die äußerste Kante feld {j: Abstand}: je Ausflug
    die Punkte (u, z) der Messung von der letzten Stelle auf der Kante bis zur nächsten (ausgedünnt). ring=False:
    offener Lauf (offenes Profil), nicht über sein Ende hinaus verbunden."""
    if not zug:
        return []
    aus = [a > feld[j] + AUSFLUG_TOL for j, a, _, _ in zug]
    if all(aus):
        return []
    sprung = 0.0
    if ring:
        start = aus.index(False)            # beim ersten Punkt auf der Kante beginnen (Zug läuft rundum)
        zug, aus = zug[start:] + zug[:start], aus[start:] + aus[:start]
        glatt = []                          # u über die Naht des Zugs (einmal rundum) fortlaufend machen
        for i, p in enumerate(zug):
            if i and abs(p[2] - sprung - glatt[-1][2]) > 10:
                sprung = p[2] - glatt[-1][2]
            glatt.append((p[0], p[1], p[2] - sprung, p[3]))
        zug = glatt
    out, lauf = [], None

    def fertig(lauf):
        us = [u for _, _, u, _ in lauf]
        if max(us) - min(us) >= AUSFLUG_BREITE and len(lauf) >= 3:
            out.append(_vereinfachen([(u, z) for _, _, u, z in lauf], 0.02))
    for i, a in enumerate(aus):
        if a and lauf is None:
            lauf = [zug[i - 1]]
        if lauf is not None:
            lauf.append(zug[i])
            if not a:
                fertig(lauf)
                lauf = None
    if lauf is not None and ring:           # Ausflug bis zum Ende des Zugs: zurück am Anfang
        j, a, u, z = zug[0]
        fertig(lauf + [(j, a, u - sprung, z)])
    return out


def _ende_ausflug(zug, ende, m, mform, s_von, s_umfang, mbreit, mschmal, rund, seite_von=None):
    """Ausflug eines komplexen Endes (Zug [(u, z)] der Messung, _ausfluege) als Sonderkontur der Eingaben: echter
    Umriss (über die äußerste Kante geschlossen), Länge = Länge des Zugs ohne die Schließkante (die ist offen),
    Lage wie eine gemessene Sonderkontur. 'ende_teil' = A/B: gehört zum Schnitt dieses Endes (kein eigener Einstich);
    'muendung' = [s von, s bis] der Abwicklung, wo der Ausflug am Ende offen ist (dort keine Schnittkante)."""
    if len(zug) < 3:
        return None
    lg = sum(math.dist(zug[i], zug[i + 1]) for i in range(len(zug) - 1))
    us, zs = [u for u, _ in zug], [z for _, z in zug]
    u_c, z_c = (max(us) + min(us)) / 2, (max(zs) + min(zs)) / 2
    dicht = _dicht_rund([[u, z] for u, z in zug], rund)
    letzt = [float(zug[-1][0]), float(zug[-1][1])]
    dicht = dicht[:len(dicht) - dicht[::-1].index(letzt)]      # ohne die Schließkante (die Mündung ist offen)
    s0 = s_von(u_c)
    umriss = [[round(z - z_c, 2), round((s_von(u) - s0 + s_umfang / 2) % s_umfang - s_umfang / 2, 2)] for u, z in dicht]
    if len(umriss) < 3 or lg <= 0:
        return None
    k = dict(art="Sonderkontur", anzahl=1, x=round(z_c, 1), gemessen=round(lg, 2), laenge=round(lg, 2),
             umriss=umriss, ende_teil=ende, text=f"Teil von Ende {ende}")
    s0, s1 = s_von(zug[0][0]), s_von(zug[-1][0])      # offene Mündung am Ende: dort keine Schnittkante
    if (s1 - s0) % s_umfang > s_umfang / 2:
        s0, s1 = s1, s0
    # die Stufe des Endumrisses liegt 0,001 mm neben der Rasterstelle; die Mündung aus den gemessenen Punkten kann
    # 0,01 mm daneben liegen – dann blieb die Stufe ganz gezeichnet (T-Schlitz am Ende 3 mm daneben, Patrick 03.11.2026)
    k["muendung"] = [round((s0 - MUENDUNG_RAND) % s_umfang, 2), round((s1 + MUENDUNG_RAND) % s_umfang, 2)]
    h = max(max(us) - min(us), max(zs) - min(zs))
    k["huelle_gemessen"] = k["huelle"] = round(h, 2)
    if mform == "Rundrohr":
        u_umfang = math.pi * (_z(m, "abm_a") or 1.0)
        k["seite"] = round(u_c / u_umfang * 360 % 360, 1)
    else:       # Kastenprofil bzw. offenes Profil (seite_von: Flächen der Skizze, skizze.s_zu_seite)
        seite, q = seite_von(s_von(u_c)) if seite_von else _kasten_seite(s_von(u_c), mbreit, mschmal)
        if abs(q) > 0.05:
            k["q"] = q
        if seite != "oben" or seite_von:
            k["seite"] = seite
    return k


def _vereinfachen(pts, tol):
    """Douglas-Peucker für einen offenen Zug [(u, z)]."""
    if len(pts) < 3:
        return list(pts)
    behalten, stapel = {0, len(pts) - 1}, [(0, len(pts) - 1)]
    while stapel:
        i0, i1 = stapel.pop()
        (x0, y0), (x1, y1) = pts[i0], pts[i1]
        lg = math.hypot(x1 - x0, y1 - y0)
        weit, k = tol, None
        for j in range(i0 + 1, i1):
            x, y = pts[j]
            d = abs((x1 - x0) * (y0 - y) - (x0 - x) * (y1 - y0)) / lg if lg > 1e-9 else math.hypot(x - x0, y - y0)
            if d > weit:
                weit, k = d, j
        if k is not None:
            behalten.add(k)
            stapel += [(i0, k), (k, i1)]
    return [pts[i] for i in sorted(behalten)]


def offen_lage(querschnitt, profil):
    """Lage der STEP-Messung im Querschnitt der Skizze für offene Profile und Flachstahl: aus dem gemessenen Umriss
    (Punkte x, y um die Mitte, von Ende A gesehen) die Drehung (0/90/180/270°), mit der er am besten auf den Umriss
    der Skizze passt (skizze.Querschnitt: U/C Steg vorne, L Schenkel a vorne und b unten, Träger/T Flansch oben).
    Ergebnis: Funktion (x, y) -> (Flächenname, Versatz quer ab Flächenmitte) oder None ohne Umriss."""
    from . import skizze as sk
    pts = [(float(x), float(y)) for x, y in querschnitt or () if x is not None and y is not None]
    if len(pts) < 4:
        return None
    try:
        qs = sk.Querschnitt(profil)
    except (ValueError, TypeError, ZeroDivisionError):
        return None
    if not qs.flaechen or not qs.umriss:
        return None
    um = qs.umriss[0]
    us, vs = [p[0] for p in um], [p[1] for p in um]
    mu, mv = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
    kanten = list(zip(um, um[1:] + um[:1]))

    def abst(p, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        lg = dx * dx + dy * dy
        t = 0.0 if lg < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / lg))
        return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)

    def drehen(r, sp):      # Blick von Ende A: u = −x, v = y (wie Umfangswinkel 90° = vorne), dann um r drehen
        c, s_ = round(math.cos(math.radians(r))), round(math.sin(math.radians(r)))
        return lambda x, y: (-sp * x * c - y * s_ + mu, -sp * x * s_ + y * c + mv)
    # gespiegelt nur, wenn es deutlich besser passt: ein L-Profil kann von Ende A gesehen das Spiegelbild der Skizze
    # sein (dasselbe Teil von B aus); Fläche und Abstand von der Ecke bleiben dabei richtig
    beste = min((sum(min(abst(f(x, y), a, b) for a, b in kanten) for x, y in pts) / len(pts) + (0.2 if sp < 0 else 0),
                 r, sp) for r in (0, 90, 180, 270) for sp in (1, -1) for f in (drehen(r, sp),))
    f = drehen(beste[1], beste[2])

    def lage(x, y):
        p = f(float(x), float(y))
        fl = min(qs.flaechen, key=lambda fl_: abst(p, fl_.p0, fl_.p1))
        q = (p[0] - fl.mitte[0]) * fl.dir[0] + (p[1] - fl.mitte[1]) * fl.dir[1]
        return fl.name, max(-fl.breite / 2, min(fl.breite / 2, q))

    def richtung(th):       # Umfangswinkel der Messung (0° oben, 90° rechts von Ende A) -> Richtung der Skizze
        x, y = -math.sin(math.radians(th)), math.cos(math.radians(th))
        u, v = (p_ - m_ for p_, m_ in zip(f(x, y), (mu, mv)))
        return round(math.degrees(math.atan2(u, v)) % 360, 1) % 360
    lage.richtung = richtung
    lage.uv, lage.qs = f, qs
    return lage


def fasen_umriss(m, offen, liste):
    """Querschnitt eines Flachstahls mit Längsfasen (Messung: Hinweis 'Querschnitt mit Längsfasen', Plan 06.11.2026
    A2) als Polygon [[u, v]] der Skizze (offen_lage: gleiche Drehung wie die Konturen), Ecken auf 0,01 mm; sonst
    None (Rechteck)."""
    if offen is None or "Längsfasen" not in str(m.get("hinweise") or ""):
        return None
    kopf = next((d for d in liste or () if isinstance(d, dict) and d.get("art") == "Ende A"), {})
    pts = [(float(x), float(y)) for x, y in kopf.get("querschnitt") or () if x is not None and y is not None]
    if len(pts) < 5:
        return None
    um = [offen.uv(x, y) for x, y in pts]
    ecken = list(um)
    weg = True
    while weg and len(ecken) > 4:           # nur Knickpunkte: Punkte auf einer Geraden (unter 0,02 mm) fallen weg
        weg = False
        for i in range(len(ecken)):
            a, p, c = ecken[i - 1], ecken[i], ecken[(i + 1) % len(ecken)]
            lg = math.hypot(c[0] - a[0], c[1] - a[1])
            if lg > 1e-9 and abs((c[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (c[1] - a[1])) / lg < 0.02:
                del ecken[i]
                weg = True
                break
    return [[round(u, 2), round(v, 2)] for u, v in ecken] if len(ecken) >= 5 else None


def offen_s(offen, x, y):
    """Punkt (x, y) der Messung (Querschnitt um die Mitte, offen_lage) als (s, Abstand) auf den Flächen der Skizze:
    s = Stelle der Abwicklung (wie skizze.s_lage), Abstand = von der Außenseite der nächsten Fläche ins Material."""
    qs = offen.qs
    u, v = offen.uv(float(x), float(y))
    beste, s0 = None, 0.0
    for fl in qs.flaechen:
        dx, dy = fl.p1[0] - fl.p0[0], fl.p1[1] - fl.p0[1]
        lg = fl.breite or 1.0
        t = max(0.0, min(lg, ((u - fl.p0[0]) * dx + (v - fl.p0[1]) * dy) / lg))
        ab = math.hypot(u - fl.p0[0] - t * dx / lg, v - fl.p0[1] - t * dy / lg)
        if beste is None or ab < beste[1] - 1e-9:
            beste = (s0 + t, ab)
        s0 += fl.breite
    return beste


def _offen_laeufe(offen, zug, wand, rest=None):
    """Gemessener Zug [[x, y, z]] eines offenen Profils: die Stücke auf der Außenseite der Wände (die Skizze zeichnet
    die Konturen außen) als Läufe [[(s, z)]] der Reihe nach, ein ganz außen liegender Zug geschlossen (erster Punkt
    am Ende wiederholt); die Innenseite derselben Kante fällt weg. rest (Liste): Punkte, die weder außen noch innen
    auf einer Fläche der Skizze liegen (z. B. auf der Abkantung eines C-Profils), kommen dort hinein."""
    # am Rand der Abwicklung (Kante eines Schenkels) knapp innen bleiben: s = 0 und s = Umfang sind bei offenen
    # Profilen verschiedene Stellen, die Skizze rechnet aber am Umfang weiter (sonst Linie quer über das Profil)
    um = offen.qs.umfang
    pk = [((min(max(sa[0], 0.01), um - 0.01), sa[1]), float(z)) for (sa, z) in
          ((offen_s(offen, x, y), z) for x, y, z in zug)]
    drin = [sa[1] <= wand / 2 + 0.05 for sa, _ in pk]
    if rest is not None:
        rest += [p for p in pk if p[0][1] > wand + 0.1]
    if all(drin):
        return [[(sa[0], z) for sa, z in pk] + [(pk[0][0][0], pk[0][1])]]
    if not any(drin):
        return []
    k = drin.index(False)                   # beim ersten Punkt innen beginnen: Läufe nicht über das Zugende teilen
    pk, drin = pk[k:] + pk[:k], drin[k:] + drin[:k]
    out, lauf = [], []
    for (sa, z), d in zip(pk, drin):
        if d:
            lauf.append((sa[0], z))
        elif lauf:
            out.append(lauf)
            lauf = []
    if lauf:
        out.append(lauf)
    return [x for x in out if len(x) >= 2]


def _offen_umriss(d, k, offen, wand):
    """Umriss einer Kontur am offenen Profil aus den gemessenen Zügen (STEP-JSON 1.21) um die Mitte der Zeile k (x,
    Seite, q): (Umriss [[dx längs, ds]], Mündung [s von, s bis] oder None, Anteil der Kanten außerhalb der Flächen
    der Skizze) oder None. Der längste Lauf auf der Außenseite; ist er offen (Kerbe vom Rand der Wand), schließt die
    Gerade über den Rand der Wand ihn, gezeichnet wird sie nicht (Mündung wie bei Ausflügen am Ende)."""
    from . import skizze as sk
    rest, alle = [], 0
    laeufe = []
    for zug in d.get("zuege") or ():
        alle += len(zug)
        laeufe += _offen_laeufe(offen, zug, wand, rest)
    if not laeufe:
        return None
    lf = max(laeufe, key=lambda x: sum(math.dist(a, b) for a, b in zip(x, x[1:])))
    geschlossen = len(lf) > 3 and lf[0] == lf[-1]
    if geschlossen:
        lf = lf[:-1]
    if len(lf) < 3:
        return None
    s0 = sk.s_lage(offen.qs, k)
    x0 = float(k.get("x") or 0)
    um = [[round(z - x0, 2), round(s - s0, 2)] for s, z in lf]
    return um, None if geschlossen else [round(lf[0][0], 2), round(lf[-1][0], 2)], len(rest) / max(alle, 1)


def _offen_ende_umriss(d, ende_b, laenge, offen, wand, ausflug=None):
    """Umriss eines komplexen Endes am offenen Profil [[s, Abstand vom Ende]] (wie _ende_umriss) aus den gemessenen
    Zügen; None ohne Züge. ausflug (Liste): Schnitte vom Ende ins Teil und zurück (z. B. T-Ausklinkung) als Züge
    [(s, z)]."""
    pts = []
    for zug in d.get("zuege") or ():
        for lf in _offen_laeufe(offen, zug, wand):
            if pts:
                pts.append(None)
            pts += lf
    if not pts:
        return None
    # Flachstahl: der Umfang ist geschlossen (rundes Ende läuft über die Schmalseite bei s = 0 weiter)
    return _ende_umriss(dict(umriss=pts), ende_b, laenge, lambda s: s, offen.qs.umfang, ausflug=ausflug,
                        rundum=offen.qs.form == "Flachstahl", offen=offen.qs.form != "Flachstahl")


def sk_s_zu_seite(qs, s):
    from . import skizze as sk
    return sk.s_zu_seite(qs, s)


def sk_querschnitt(form, a, b, wand, r):
    """Querschnitt der Skizze für das gemessene Profil (Eckradius der Messung)."""
    from . import skizze as sk
    return sk.Querschnitt(dict(form=form, a=a, b=b if form != "Rundrohr" else None, wand=wand, r_aussen=r))


GEHRUNG_2D_TOL = 0.1      # mm: so genau muss ein komplexes Ende einer Gehrung folgen (Messung ±0,08), damit es als Gehrung gilt


def gehrung_aus_umriss(qs, umriss):
    """Komplexes Ende (gemessener Umriss [[s, Abstand]]) als Gehrung erkennen, auch wenn die STEP schon 2D geschnitten
    ist (Schnittfläche 90° zur Oberfläche statt eben, Innenkante unter der Außenkante, Patrick 27.10.2026): die
    Außenkante liegt auf der Gehrungsebene ('aussen_mass', Editor wie die STEP). Nur Richtungen 0/90/180/270°.
    Ergebnis dict(winkel, richtung, aussen_mass) oder None, wenn die Gehrung den Umriss nicht überall auf
    GEHRUNG_2D_TOL trifft (dann bleibt das Ende komplex, genau wie gemessen)."""
    from . import skizze as sk
    um = sk._ende_umriss(qs, umriss)
    if um is None or not (qs.r or qs.form in sk.KASTEN_RUND):
        return None
    n = max(200, int(qs.umfang))
    pkt = []
    for i in range(n):
        s = qs.umfang * i / n
        (u, v), _ = qs.s_zu_uv(s)
        ur, vr, _ = sk.rund_ort(qs, u, v)
        pkt.append((ur, vr, um(sk.uv_zu_s(qs, ur, vr))))

    def ebene(auswahl):
        # Ausgleichsebene Abstand = k0 − k1·u − k2·v (kleinste Quadrate, Normalgleichungen 3×3)
        a_ = [[0.0] * 3 for _ in range(3)]
        r_ = [0.0] * 3
        for u, v, d in auswahl:
            x = (1.0, -u, -v)
            for i in range(3):
                r_[i] += x[i] * d
                for j in range(3):
                    a_[i][j] += x[i] * x[j]
        try:
            for i in range(3):          # Gauß ohne Pivot reicht (gut gestellt bei vielen Punkten ums Rohr)
                for j in range(i + 1, 3):
                    f = a_[j][i] / a_[i][i]
                    a_[j] = [a_[j][k] - f * a_[i][k] for k in range(3)]
                    r_[j] -= f * r_[i]
            k = [0.0] * 3
            for i in (2, 1, 0):
                k[i] = (r_[i] - sum(a_[i][j] * k[j] for j in range(i + 1, 3))) / a_[i][i]
        except ZeroDivisionError:
            return None
        t = math.hypot(k[1], k[2])
        if t < 1e-4:
            return None
        th = math.degrees(math.atan2(k[1], k[2])) % 360
        if min(abs(th - q) for q in (0, 90, 180, 270, 360)) > 0.5:
            return None
        return round(math.degrees(math.atan(t)), 2), float(round(th / 90) * 90 % 360)

    def fehler(e):
        return max(abs(sk.schnitt_x(qs, e, u, v) - d) for u, v, d in pkt)
    erst = ebene(pkt)
    if erst is None or not 0 < erst[0] < 80:
        return None
    e = dict(winkel=erst[0], richtung=erst[1], aussen_mass=True)
    return e if fehler(e) <= GEHRUNG_2D_TOL else None


ROHRANSCHLUSS = "Rohranschluss"     # Form eines Endes, das auf einem Gegenrohr sitzt (aus der STEP erkannt)
GEGEN_TOL = 0.1           # mm: so genau muss das Gegenrohr den gemessenen Umriss treffen (wie GEHRUNG_2D_TOL)
SATTEL_TOL = 0.03         # mm: Sattel aus dem Umriss allein (sattel_aus_umriss, Punkte auf 0,01 mm gerundet)


def sattel_aus_umriss(qs, umriss):
    """Sattel (Gegenrohr rechtwinklig, ohne Versatz) aus dem Umriss eines komplexen Rundrohr-Endes, wenn die Messung
    keine Zylinderfläche des Gegenrohrs liefert (Netz-/B-Spline-Fläche, z. B. STEP aus dem eigenen Export: S7
    Rundreise, ein Sattel Ø 76,1 kam als „komplex“ zurück). Ø aus der Tiefe t: R = (r² + t²) / 2t; die Achse zeigt
    auf die tiefsten Stellen. Gilt nur, wenn das Gegenrohr den Umriss überall auf GEGEN_TOL trifft
    (gegen_aus_messung) – sonst None und das Ende bleibt komplex wie gemessen."""
    if not qs.r or not umriss or len(umriss) < 3:
        return None
    xs = [float(p[1]) for p in umriss]
    t = max(xs) - min(xs)
    if t <= 0.5 or min(xs) > 0.05:
        return None
    rg = (qs.r ** 2 + t * t) / (2 * t)
    if rg < qs.r - 1e-6:
        return None
    s_tief = float(max(umriss, key=lambda p: float(p[1]))[0])
    (u, v), _ = qs.s_zu_uv(s_tief % qs.umfang)
    # die tiefste Stelle liegt in Richtung der Achse des Gegenrohrs ((sin θ, cos θ) = (u, v), wie eine Gehrung)
    a = math.degrees(math.atan2(u, v))
    for th in sorted({round((a + k) % 360, 2) for k in (0, 180)}):
        g = gegen_aus_messung(qs, dict(d=round(2 * rg, 2), richtung=th), umriss)
        g = _sattel_d_nachziehen(qs, g, umriss) if g else None
        if g:
            return g
    return None


def _sattel_d_nachziehen(qs, g, umriss):
    """Ø des Gegenrohrs an den Punkten des Umrisses nachziehen (die Tiefe allein ist auf 0,01 mm gerundet, der Ø lag
    so 0,03 mm daneben): kleinste Fehlerquadratsumme (mittelt die Rundung der Punkte), ±1 mm um den Startwert, auf
    0,01 mm; gegen_aus_messung hat den Umriss schon auf GEGEN_TOL geprüft."""
    from . import durchdringung as dd, skizze as sk
    orte = []
    for s_, x in umriss:
        (u, v), _ = qs.s_zu_uv(float(s_) % qs.umfang)
        ur, vr, _ = sk.rund_ort(qs, u, v)
        orte.append((ur, vr, float(x)))

    def fehler(d):
        h = dict(g, d=d)
        try:
            return sum((dd.schnitt_x(qs, h, u, v) - x) ** 2 for u, v, x in orte)
        except (ValueError, ZeroDivisionError):
            return math.inf
    lo, hi = max(2 * qs.r, g["d"] - 1.0), g["d"] + 1.0
    for _ in range(40):                         # Goldener Schnitt
        m1, m2 = hi - (hi - lo) * 0.618, lo + (hi - lo) * 0.618
        if fehler(m1) <= fehler(m2):
            hi = m2
        else:
            lo = m1
    d = round((lo + hi) / 2, 2)
    g = dict(g, d=d) if fehler(d) <= fehler(g["d"]) else g
    try:
        weit = max(abs(dd.schnitt_x(qs, g, u, v) - x) for u, v, x in orte)
    except (ValueError, ZeroDivisionError):
        return None
    # ohne Zylinderfläche der Messung strenger als GEGEN_TOL: ein Fischmaul mit Langloch am Ende (S08) passte sonst
    # „auf 0,1 mm“ und lag im Editor 0,27 mm neben der STEP
    return g if weit <= SATTEL_TOL else None


def gegen_aus_messung(qs, gm, umriss):
    """Rohranschluss der Messung (Ende "gegenrohr": d, richtung, winkel, versatz; Patrick 30.10.2026) als Gegenrohr
    des Rohr-Editors (durchdringung: d, winkel, versatz, lage bzw. drehung beim Rundrohr). Die Achse liegt in der
    Skizze in Richtung (sin θ, cos θ) wie eine Gehrungsrichtung, der Versatz der Messung zeigt auf θ + 90°.
    Ergebnis dict oder None, wenn das Gegenrohr den gemessenen Umriss nicht überall auf GEGEN_TOL trifft (dann
    bleibt das Ende komplex, genau wie gemessen) – Grundregel: Kontur 100 % wie in der STEP."""
    from . import durchdringung as dd, skizze as sk
    if not isinstance(gm, dict) or _z(gm, "d") <= 0 or qs.form not in dd.GESCHLOSSEN:
        return None
    th, w, vm = _z(gm, "richtung") % 360, _z(gm, "winkel"), _z(gm, "versatz")
    if qs.r:
        d = (90.0 - th + 180) % 360 - 180          # Achse (cos d, sin d) = (sin θ, cos θ)
        if d > 90 or d <= -90:                      # Achse andersherum: Winkel und Versatz drehen das Vorzeichen
            d, w, vm = (d + 180 + 180) % 360 - 180, -w, -vm
        g = dict(d=round(_z(gm, "d"), 3), winkel=round(w, 2), versatz=round(-vm, 2), drehung=round(d, 2))
    else:
        q = round(th / 90) % 4
        if abs(th - round(th / 90) * 90) > 0.5:     # Rechteckrohr: Achse nur längs einer Seite
            return None
        # 90° (+u) / 270° (−u): waagerecht, y = v; 0° (+v) / 180° (−v): senkrecht, y = u
        vz = 1 if q in (0, 1) else -1
        g = dict(d=round(_z(gm, "d"), 3), winkel=round(vz * w, 2),
                 versatz=round(-vz * vm if q in (1, 3) else vz * vm, 2))
        if q in (0, 2):
            g["lage"] = dd.SENKRECHT
    lage = g.pop("lage", None)
    g = {k: v for k, v in g.items() if k == "d" or abs(v) >= 0.005}
    if lage:
        g["lage"] = lage
    if abs(_z(g, "winkel")) > 80:
        return None
    um = sk._ende_umriss(qs, umriss) if umriss else None
    if um is None:
        return None
    n = max(200, int(qs.umfang))
    try:
        dd.ende_gegen(qs, g)
        for i in range(n):
            (u, v), _ = qs.s_zu_uv(qs.umfang * i / n)
            ur, vr, _ = sk.rund_ort(qs, u, v)
            if abs(dd.schnitt_x(qs, g, ur, vr) - um(sk.uv_zu_s(qs, ur, vr))) > GEGEN_TOL:
                return None
    except (ValueError, ZeroDivisionError):
        return None
    return g


STUTZEN_MIN_D = 15.0       # mm: kleinere Bohrungen bleiben Bohrungen (Gewinde, Bohren, Preis je Stück)
STUTZEN_MIN_ANTEIL = 0.3   # Anteil an Rohr-Ø bzw. Breite der Fläche, ab dem ein rundes Loch ein Stutzen-Durchbruch ist


def _punkte_3d(pts, schritt=0.25):
    """Geschlossenen Linienzug [(x, u, v)] fein unterteilen (Vergleich zweier Umrisse auf GEGEN_TOL)."""
    out = []
    for i, a in enumerate(pts):
        b = pts[(i + 1) % len(pts)]
        n = max(1, math.ceil(math.dist(a, b) / schritt))
        out += [tuple(a[j] + (b[j] - a[j]) * k / n for j in range(3)) for k in range(n)]
    return out


def _umriss_abstand(p, q):
    """Größter Abstand zweier geschlossener Linienzüge [(x, u, v)] in beide Richtungen (Hausdorff) [mm]: Punkte alle
    0,5 mm gegen die Strecken des anderen Zugs (genau). Ohne numpy: das Windows-Paket enthält es nicht (0.9.231
    brach der STEP-Import mit „No module named numpy“ ab)."""
    w = 0.0
    for x, y in ((p, q), (q, p)):
        strecken = []
        for i, a in enumerate(y):
            b = y[(i + 1) % len(y)]
            d = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
            strecken.append((a, d, d[0] * d[0] + d[1] * d[1] + d[2] * d[2]))
        for pt in _punkte_3d(x, 0.5):
            best = math.inf
            for a, d, ll in strecken:
                e0, e1, e2 = pt[0] - a[0], pt[1] - a[1], pt[2] - a[2]
                t = 0.0 if ll <= 0 else min(1.0, max(0.0, (e0 * d[0] + e1 * d[1] + e2 * d[2]) / ll))
                f0, f1, f2 = e0 - t * d[0], e1 - t * d[1], e2 - t * d[2]
                q2 = f0 * f0 + f1 * f1 + f2 * f2
                if q2 < best:
                    best = q2
                    if best <= w * w:       # trägt nicht mehr zum Maximum bei
                        break
            w = max(w, math.sqrt(best))
    return w


def durchbruch_aus_messung(qs, profil, d, s_von):
    """Rundes Loch der Messung mit Gegenrohrachse (Kontur "stutzen", STEP-JSON 1.25; Patrick 31.10.2026) als Zeile
    Durchbruch (Stutzen eines abgehenden Rohrs: d, winkel, versatz bzw. q, seite, x) – nur wenn der Umriss des
    Durchbruchs den gemessenen Umriss überall auf GEGEN_TOL trifft (Grundregel: Kontur 100 % wie in der STEP), sonst
    None (bleibt Bohrung). Vorzeichen von Winkel und Versatz: die erste Variante, die die Messung trifft."""
    from . import durchdringung as dd, skizze as sk
    from .schneidweg import DURCHBRUCH, durchbruch_ergaenzen
    st = d.get("stutzen")
    um = d.get("umriss")
    if not isinstance(st, dict) or _z(st, "d") <= 0 or not um or len(um) < 3 or qs.form not in dd.GESCHLOSSEN:
        return None
    dm, th, w, vm = _z(st, "d"), _z(st, "richtung") % 360, _z(st, "winkel"), _z(st, "versatz")
    if abs(w) > 60:
        return None
    mess = []
    for u, z in um:
        (pu, pv), _ = qs.s_zu_uv(s_von(float(u)) % qs.umfang)
        mess.append((float(z), *sk.rund_ort(qs, pu, pv)[:2]))
    kandidaten = []
    if qs.r:
        if abs(vm) >= qs.r:
            return None
        dq = math.degrees(math.asin(vm / qs.r))
        for s1 in (1, -1):
            for s2 in ([1, -1] if w else [1]):
                for s3 in ([1, -1] if vm else [1]):
                    kandidaten.append(dict(seite=round((th + s1 * dq) % 360, 2), winkel=round(s2 * w, 2),
                                           versatz=round(s3 * vm, 2)))
    else:
        if abs(th - round(th / 90) * 90) > 0.5:
            return None
        seite, q0 = _kasten_seite(s_von(float(d["u"])), max(qs.B, qs.H), min(qs.B, qs.H)) if d.get("u") is not None \
            else ("oben", 0.0)
        for q in dict.fromkeys((round(vm, 2), round(-vm, 2), round(q0, 2))):
            for s2 in ([1, -1] if w else [1]):
                k = dict(seite=seite, winkel=round(s2 * w, 2))
                if abs(q) > 0.005:
                    k["q"] = q
                kandidaten.append(k)
    for k in kandidaten:        # erste passende Variante (die direkte zuerst), sonst bleibt es eine Bohrung
        z = dict(art=DURCHBRUCH, anzahl=1, x=round(_z(st, "x"), 2), d=round(dm, 3), **k)
        z = {k_: v for k_, v in z.items() if k_ not in ("winkel", "versatz") or abs(v) >= 0.005}
        e = durchbruch_ergaenzen(z, profil)
        if not e.get("umriss"):
            continue
        pts, _ = sk.platzieren(qs, dict(x=e["x"], eingabe=e))
        if _umriss_abstand(mess, pts) <= GEGEN_TOL:
            return e            # mit Umriss, Länge und Hüllmaß (3D und Skizze ohne erneutes Ergänzen)
    return None


def _stutzen_zeile(d, m, mform, ma, mb, r_mess, s_von):
    """Zeile Durchbruch für eine große runde Bohrung mit Gegenrohrachse (durchbruch_aus_messung) oder None."""
    if not isinstance(d.get("stutzen"), dict) or mform not in ("Rundrohr", "Quadratrohr", "Rechteckrohr"):
        return None
    dm = float(d["durchmesser"])
    breite = ma if mform == "Rundrohr" else min(ma, mb)
    if dm < STUTZEN_MIN_D or dm < STUTZEN_MIN_ANTEIL * breite:
        return None
    profil = dict(form=mform, a=ma, b=mb if mform != "Rundrohr" else None, wand=_wand(m), r_aussen=r_mess)
    try:
        return durchbruch_aus_messung(sk_querschnitt(mform, ma, mb, _wand(m), r_mess), profil, d, s_von)
    except (ValueError, TypeError, ZeroDivisionError):
        return None


def rechner_eingaben(m, form, a=None, b=None, d3=False):
    """Konturen und Enden der Messung als Eingaben des Schneidweg-Rechners (positionen.technik, Quelle
    'STEP-Import'): Art und Maße wie gemessen, Lage (z ab Ende A, Winkel bzw. Seite und Versatz), gemessene
    Schnittlänge und Hüllmaß ('gemessen', 'huelle_gemessen'), Gravur als Länge. Solange die Maße einer Zeile
    unverändert bleiben, rechnet der Rechner mit der gemessenen Länge. Nur innen liegende Merkmale fehlen;
    ohne Konturliste (ältere STEP-Import.exe) None.
    d3 (Häkchen 3D-Schnittbearbeitung im Prüfdialog): Gehrungen an den Enden werden Gehrungen in 3D, schräge
    Bohrungen (ab 0,5°) Bohrungen in 3D mit Neigung längs/quer (STEP-JSON 1.5; ältere Messungen nur mit dem Betrag
    als Neigung längs und dem Text „3D prüfen“). Ohne d3 bleibt alles 2D."""
    from .schneidweg import ACHSE_ZWEI, ACHSEN, QUELLE_STEP, messprofil_text
    try:
        liste = json.loads(m.get("konturen_liste") or "[]")
    except (TypeError, ValueError):
        return None
    if not isinstance(liste, list) or not liste:
        return None
    a_, b_ = float(a or 0), float(b or a or 0)
    if form == vieleckprofile.FORM and vieleckprofile.gueltig(a_, b_):
        # Vieleckrohr (Q2): Profil = Schlüsselweite/Seitenzahl, Lage der Konturen auf dem Hüllrechteck wie beim
        # Sonderprofil; gleiches Profil wie gemessen: das gemessene Hüllrechteck (unverändert gegenüber vorher)
        v = vieleckprofile.aus_messung(m)
        gleich = v and abs(v[0] - a_) <= 0.01 and vieleckprofile.seitenzahl(v[1]) == vieleckprofile.seitenzahl(b_)
        a_, b_ = (_z(m, "abm_a"), _z(m, "abm_b") or _z(m, "abm_a")) if gleich else vieleckprofile.huelle(a_, b_)
    breit, schmal = max(a_, b_), min(a_, b_)
    kasten = form in ("Quadratrohr", "Rechteckrohr")
    # echte Umrisse (Sonderkontur, Gravur, komplexe Enden) liegen auf dem gemessenen Querschnitt; bei anderem Profil
    # überträgt sie schneidweg.kontur_umstellen
    mform = m.get("profilform") or form
    ma = _z(m, "abm_a") or a_
    mb = _z(m, "abm_b") or ma
    mbreit, mschmal, mkasten = max(ma, mb), min(ma, mb), mform in KASTEN_MESS
    # Umfangsposition der Messung (Außenkontur mit gemessenem Eckradius) -> Stelle der Skizze; Flachoval: Halbkreise
    # = Ecken mit Radius H/2 (Supportpaket 30.11.2026), Umfangsposition der Messung ab der Mitte der Breitseite oben
    r_mess = (mschmal / 2 if mform == ovalprofile.FLACHOVAL else kasten_radius(m, mbreit, mschmal)) if mkasten else None
    s_von, s_umfang = umfang_skizze(mform, mbreit, mschmal, ma, r_mess or 0.0)
    offen = None
    if form in OFFEN:
        kopf = next((d for d in liste if isinstance(d, dict) and d.get("art") == "Ende A"), {})
        offen = offen_lage(kopf.get("querschnitt"), dict(
            form=form, a=a_, b=b_ if b else None, wand=_z(m, "wandstaerke") or _wand(m),
            profil_id=m.get("normprofil") or m.get("profil_id_vorschlag")))
    eing = dict(quelle=QUELLE_STEP, a={}, b={}, konturen=[])
    gravur_zeilen = 0.0
    mp = messprofil_text(m["profilform"], *profil_masse(m), _wand(m)) \
        if m.get("profilform") and _z(m, "abm_a") > 0 else None       # gemessener Querschnitt (Profilwechsel)
    if d3:
        eing["d3"] = True
    sm = schenkel_messprofil(m)
    if sm and _z(m, "laenge") > 0 and not rohr_geschlossen(m):  # Winkel/U/C: Schenkel kürzen bei größerem Profil
        eing.update(l_step=round(_z(m, "laenge"), 1),
                    schenkel_mess=messprofil_text(sm["form"], sm["a"], sm["b"], sm["wand"]))
        if "stege=virtuell" in (m.get("sicherheit") or ""):    # Stege und Längsschnitte schon gemessen
            eing["stege_virtuell"] = True
        if m.get("_pfad"):          # STEP-Datei: Profilwechsel in der Tabelle misst das virtuelle Bauteil neu
            eing.update(step_datei=str(m["_pfad"]), step_koerper=int(_z(m, "koerper") or 1))
    if _z(m, "volumen") > 0:          # MAT-019: gemessenes Volumen [mm³] für die Gewichtsprüfung im Angebots-Check
        eing["volumen_step"] = round(_z(m, "volumen"), 1)
    vv = virtuell.volumen(m)
    if vv and _z(m, "laenge") > 0:     # virtuelles Bauteil mit Stegen bzw. Ringen: Gewicht, STEP-Export, Zeichnung
        eing.update(volumen_teil=round(vv[0], 1), volumen_gezeichnet=round(vv[1], 1),
                    l_step=eing.get("l_step") or round(_z(m, "laenge"), 1))
        if _stege(m):
            eing["offen_virtuell"] = True
        if m.get("_pfad"):
            eing.update(step_datei=str(m["_pfad"]), step_koerper=int(_z(m, "koerper") or 1))
    lippe = re.search(r"Abkantung ([0-9.]+) mm", m.get("hinweise") or "") if form == "C-Profil" else None
    if lippe:                   # C-Profil: Abkantung wie in der STEP (Skizze und 3D)
        eing["c_lippe"] = float(lippe.group(1))
        if mp:
            eing["c_lippe_profil"] = mp
    if r_mess is not None and kasten and mkasten and mform != ovalprofile.FLACHOVAL and mp:    # Eckradius der STEP-Datei: Skizze und 3D wie die STEP
        eing.update(r_step=r_mess, r_step_profil=mp)
        f_mess = kasten_fase(m, mbreit, mschmal, _z(m, "wandstaerke") or _wand(m))
        if f_mess:              # Ecken mit 45°-Fasen statt Radien (REF08): Skizze und 3D wie die STEP
            eing.update(fase_step=f_mess, fase_step_profil=mp)
    qs_step = fasen_umriss(m, offen, liste) if form == "Flachstahl" and mp else None
    if qs_step:                 # Flachstahl mit Längsfasen (Schneidkante): Querschnitt in Skizze und 3D wie die STEP
        eing.update(querschnitt_step=qs_step, querschnitt_step_profil=mp)
    for d in liste:
        if not isinstance(d, dict):
            continue
        art = d.get("art")
        if art in ("Ende A", "Ende B"):
            e = dict(gemessen=round(float(d.get("schnittlaenge") or 0), 2), form=d.get("form"))
            if mp:
                e["messprofil"] = mp
            if d.get("huellmass"):
                e["huelle_gemessen"] = round(float(d["huellmass"]), 2)
            if d.get("form") in ("Gehrung", "Schrägschnitt zweiachsig") and d.get("gehrung"):
                e["winkel"] = round(float(d["gehrung"]), 2)
                r = d.get("richtung")
                if r is not None:
                    e["richtung"] = float(r) % 360 if not offen else offen.richtung(float(r))
                    # Achse passend zur Richtung (Breitseite oben: 0°/180° kippt über die kürzere Seite)
                    quer = schmal if e["richtung"] % 180 == 0 else breit
                    e["achse"] = ACHSEN[0] if abs(quer - a_) < 1e-6 else ACHSEN[1]
                if d.get("form") == "Schrägschnitt zweiachsig" and d.get("um_x") is not None \
                        and d.get("um_y") is not None:
                    # um_x kippt über die senkrechte Ausdehnung (Breitseite oben: die schmale Seite), um_y über
                    # die waagrechte; über Höhe = über Maß a
                    senk, waag = float(d["um_x"]), float(d["um_y"])
                    a_senk = abs(schmal - a_) < 1e-6
                    e.update(achse=ACHSE_ZWEI, winkel_h=round(senk if a_senk else waag, 2),
                             winkel_b=round(waag if a_senk else senk, 2))
                if nicht_senkrecht(d):      # ebene Gehrung (Konstruktion): 3D wie in der STEP, sonst 2D gefertigt
                    if d3:                  # = lange Seite um Wand · tan(Winkel) kürzer (Patrick 28.10.2026, a)
                        e["d3"] = True
                else:
                    e["aussen_mass"] = True     # schon 2D in der STEP: Außenkante auf der Gehrungsfläche wie dort
                if d.get("form") == "Gehrung" and abs(e["winkel"]) >= 80 and (mform == "Rundrohr" or mkasten):
                    # ab 80° rechnet schneidweg keine Gehrung (Schnittlänge = Messung): Verlauf als Umriss, damit
                    # Skizze und 3D wie die STEP zeichnen (Befund E08, vorher gerade gezeichnet)
                    try:
                        from . import skizze as sk_
                        um = sk_.gehrung_umriss(sk_querschnitt(mform, ma, mb, _wand(m), r_mess), e)
                    except (ValueError, TypeError, ZeroDivisionError):
                        um = None
                    if um:
                        e["umriss"] = um
            if d.get("schwenk") is not None:
                e["schwenk"] = round(float(d["schwenk"]), 2)
            if d.get("fase") and _z(d, "fase_tiefe") > 0:
                # Fase am Ende (Patrick 25.11.2026): im Editor wie in der STEP; durch die ganze Wand und mit
                # 3D-Bearbeitung ein 3D-Schnitt mit der Neigung der Fase, sonst nicht gelasert (22.10.2026)
                e["fase"] = dict(tiefe=round(_z(d, "fase_tiefe"), 3), ganze_wand=d.get("fase_ganze_wand") is True,
                                 hoehe=round(_z(d, "fase_hoehe"), 3) or None,
                                 winkel=round(_z(d, "fase_winkel"), 2) if d.get("fase_winkel") is not None else None)
                if d3 and fase_3d(d):
                    e["d3"] = True
            if d.get("flaechen") and d.get("huelle"):        # 3D-Ende (STEP-JSON 1.8): Flächen der Messung
                e.update(flaechen=d["flaechen"], huelle=d["huelle"])
            if d.get("form") == "komplex" and offen and d.get("zuege"):
                # offenes Profil, z. B. Ausklinkung am Ende (Patrick 28.10.2026): Umriss auf den Flächen der Skizze
                ausflug = []
                um = _offen_ende_umriss(d, art == "Ende B", _z(m, "laenge"), offen, _z(m, "wandstaerke") or _wand(m),
                                        ausflug)
                if um:
                    e["umriss"] = um
                    for zug in ausflug:     # Schnitt vom Ende ins Teil und zurück: Sonderkontur am Ende
                        k = _ende_ausflug(zug, art[-1], m, mform, lambda s_: s_, offen.qs.umfang, 0, 0, False,
                                          lambda s_: sk_s_zu_seite(offen.qs, s_ % offen.qs.umfang))
                        if k:
                            e["gemessen"] = round(max(e["gemessen"] - k["gemessen"], 0.0), 2)
                            if mp:
                                k["messprofil"] = mp
                            eing["konturen"].append(k)
            if d.get("form") == "komplex" and (mform == "Rundrohr" or mkasten):     # Umriss für die Abwicklung
                ausflug = []
                u_umf = math.pi * ma if mform == "Rundrohr" else 2 * (mbreit + mschmal) - (8 - 2 * math.pi) * (r_mess or 0)
                um = _ende_umriss(d, art == "Ende B", _z(m, "laenge"), s_von, s_umfang, ausflug=ausflug,
                                  u_umfang=u_umf)
                g2 = gg = None
                if um and not ausflug and d.get("gegenrohr"):  # Rohranschluss: als Gegenrohr bearbeitbar
                    gg = gegen_aus_messung(sk_querschnitt(mform, ma, mb, _wand(m), r_mess), d["gegenrohr"], um)
                elif um and not ausflug and mform == "Rundrohr":
                    gg = sattel_aus_umriss(sk_querschnitt(mform, ma, mb, _wand(m), r_mess), um)
                if gg:
                    e.update(gegen=gg, form=ROHRANSCHLUSS)
                    e.pop("schwenk", None)
                elif um and not ausflug:    # schon 2D geschnittene Gehrung (oder ebene): als Gehrung übernehmen
                    try:
                        g2 = gehrung_aus_umriss(sk_querschnitt(mform, ma, mb, _wand(m), r_mess), um)
                    except (ValueError, TypeError, ZeroDivisionError):
                        g2 = None
                if g2:
                    quer = mschmal if g2["richtung"] % 180 == 0 else mbreit
                    e.update(g2, form="Gehrung", achse=ACHSEN[0] if abs(quer - a_) < 1e-6 else ACHSEN[1])
                    e.pop("schwenk", None)
                elif um and not gg:
                    e["umriss"] = um
                    # Konturart erkennen (V/U/Bogen/Stufen …), der Umriss bleibt maßgebend; mit Schnitt ins Teil und
                    # zurück (Hinterschnitt) nur als Ausklinkung mit Freimachung
                    try:
                        er = endkontur.erkennen(sk_querschnitt(mform, ma, mb, _wand(m), r_mess), um,
                                                nur_freimachung=bool(ausflug))
                    except (ValueError, TypeError, ZeroDivisionError):
                        er = None
                    if er:
                        e["kontur_erkannt"] = er
                    for zug in ausflug:     # Schnitt vom Ende ins Teil und zurück: Sonderkontur am Ende
                        k = _ende_ausflug(zug, art[-1], m, mform, s_von, s_umfang, mbreit, mschmal, bool(r_mess))
                        if k:
                            e["gemessen"] = round(max(e["gemessen"] - k["gemessen"], 0.0), 2)
                            if mp:
                                k["messprofil"] = mp
                            eing["konturen"].append(k)
            um_ = e.get("umriss")
            if e.get("fase") and um_ and max(float(q[1]) for q in um_) - min(float(q[1]) for q in um_) < 0.1:
                e.pop("umriss")     # Umriss = Außenkante der Fase (gerade um das Rohr): die Fase zeichnet das Ende
            if e["gemessen"] > 0:
                if mp and isinstance(d.get("dicken"), dict) and d["dicken"]:     # Dickenprofil (Laserzeit)
                    e["dicken"] = d["dicken"]
                eing["a" if art == "Ende A" else "b"] = e
            continue
        if art == "Gravur" and d.get("z") is not None and d.get("schnittlaenge"):
            k = dict(art="Gravur", anzahl=1, x=round(float(d["z"]), 1), laenge=round(float(d["schnittlaenge"]), 1))
            if d.get("tiefe"):
                k["tiefe"] = round(float(d["tiefe"]), 2)
            gravur_zeilen += k["laenge"]
        elif art == "Fließloch" and d.get("z") is not None and d.get("durchmesser"):
            k = dict(anzahl=1, x=round(float(d["z"]), 1))   # Flowdrill: nicht im Schneidweg, Lage wie gemessen
        elif not d.get("durchgehend") or d.get("z") is None or not d.get("schnittlaenge"):
            continue
        else:
            k = dict(anzahl=1, x=round(float(d["z"]), 1), gemessen=round(float(d["schnittlaenge"]), 2))
        if d.get("huellmass"):
            k["huelle_gemessen"] = round(float(d["huellmass"]), 2)
        lage = float(d.get("richtung") or 0)
        laengs = 45 < lage % 180 < 135          # Längsrichtung der Kontur entlang der Rohrachse
        umriss = _umriss_relativ(d, s_von, s_umfang, bool(r_mess), math.pi * ma if mform == "Rundrohr" else
                                 2 * (mbreit + mschmal) - (8 - 2 * math.pi) * (r_mess or 0)) \
            if mform == "Rundrohr" or mkasten else None
        eck_r = 0
        aus_ = UMRISS_AUSDUENNUNG if mkasten else 0.0       # ebene Wand: Ausdünnung der Messung nicht als Abweichung
        if umriss and art in ("Langloch", "Rechteckausschnitt") and min(lage % 90, 90 - lage % 90) > SCHRAEG_LAGE:
            # schräg liegendes Langloch/Rechteck (z. B. 30° zur Achse, Patrick 28.10.2026): die Zeilen Langloch und
            # Rechteck kennen nur längs/quer – als Sonderkontur mit dem gemessenen Umriss, sonst bis 8 mm daneben
            art = "Sonderkontur"
        elif umriss and art == "Rechteckausschnitt" and d.get("laenge") and d.get("breite") and \
                _grundform_abweichung(umriss, art, float(d["laenge"]), float(d["breite"]), laengs,
                                      ausduennung=aus_) > GRUNDFORM_TOL \
                and _eckradius(d) and _grundform_abweichung(umriss, art, float(d["laenge"]), float(d["breite"]),
                                                            laengs, r=_eckradius(d), ausduennung=aus_) <= GRUNDFORM_TOL:
            # Rechteck mit Eckradien (z. B. R3 gelasert/gefräst, Patrick 31.10.2026): Zeile Rechteck mit Radius statt
            # Sonderkontur, bleibt im Editor mit Maßen bearbeitbar
            eck_r = round(_eckradius(d), 1)
        elif umriss and art in ("Langloch", "Rechteckausschnitt") and d.get("laenge") and d.get("breite") and \
                _grundform_abweichung(umriss, art, float(d["laenge"]), float(d["breite"]), laengs,
                                      ausduennung=aus_) > GRUNDFORM_TOL:
            # Umriss ist kein echtes Langloch/Rechteck der Abwicklung (z. B. Langloch quer um ein Rundrohr: die
            # Enden sind abgewickelt keine Halbkreise, galt als Rechteck, 1,9 mm daneben; Rechteck mit Eckradien;
            # Patrick 31.10.2026): Sonderkontur mit dem gemessenen Umriss
            art = "Sonderkontur"
        elif art == "Bohrung" and umriss and d.get("durchmesser") and not (d3 and float(d.get("schraeg") or 0)
                                                                          >= SCHRAEG_3D) and \
                _bohrung_ellipse(float(d["durchmesser"]), float(d.get("schraeg") or 0)) > GRUNDFORM_TOL and \
                not _stutzen_zeile(d, m, mform, ma, mb, r_mess, s_von):    # Stutzen: Durchbruch trifft die STEP
            # schräge oder außermittige Bohrung ohne 3D-Schnitt (Patrick 31.10.2026): außen eine Ellipse, kein Kreis –
            # als Sonderkontur mit dem gemessenen Umriss (wie in der STEP), sonst bis 0,6 mm daneben
            art = "Sonderkontur"
            k["text"] = f"schräge Bohrung Ø{dez(float(d['durchmesser']))} ({dez(round(float(d['schraeg']), 1))}°): " \
                        "Umriss wie STEP"
        elif art == "Bohrung" and umriss and mkasten and d.get("durchmesser") and \
                not (d3 and float(d.get("schraeg") or 0) >= SCHRAEG_3D) and \
                _kreis_abweichung(umriss, float(d["durchmesser"]), UMRISS_AUSDUENNUNG) > GRUNDFORM_TOL and \
                not _stutzen_zeile(d, m, mform, ma, mb, r_mess, s_von):
            # Bohrung ganz oder teilweise im Eckradius eines Quadrat-/Rechteckrohrs (Patrick 03.11.2026: „wirklich
            # jede Kontur“): abgewickelt kein Kreis – Sonderkontur mit dem Umriss der STEP, sonst bis 0,9 mm daneben
            art = "Sonderkontur"
            k["text"] = f"Bohrung Ø{dez(float(d['durchmesser']))} auf der Rundung: Umriss wie STEP"
        if art == "Gravur":
            if umriss:
                k["umriss"] = umriss
        elif art == "Sonderkontur":
            k.update(art="Sonderkontur", laenge=k["gemessen"], huelle=k.get("huelle_gemessen"))
            if umriss:
                k["umriss"] = umriss
                fe_ = form_erkennung.erkennen(umriss)   # Form beschreiben (Langloch schräg, Sechseck …)
                if fe_:
                    k["form_erkannt"] = fe_
                    if not k.get("text"):
                        k["text"] = form_erkennung.text(k)
                ui = _umriss_relativ(dict(d, umriss=d["umriss_innen"]), s_von, s_umfang, bool(r_mess),
                                     math.pi * ma if mform == "Rundrohr" else
                                     2 * (mbreit + mschmal) - (8 - 2 * math.pi) * (r_mess or 0)) \
                    if d.get("umriss_innen") and nicht_senkrecht(d) else None
                if ui and len(ui) >= 3:
                    # schräge Schnittfläche (Patrick 25.11.2026): Rand innen wie gemessen; mit 3D am Teil ein
                    # 3D-Schnitt wie in der STEP, ohne 3D an der Innenkante mit 90° durch die Wand
                    if d3:
                        k.update(umriss_innen=ui, d3=True, schwenk=round(float(d["schwenk"]), 2))
                    else:
                        k.update(umriss=ui, umriss_step=umriss, gemessen_step=k["gemessen"], gemessen=round(sum(
                            math.dist(ui[i], ui[(i + 1) % len(ui)]) for i in range(len(ui))), 2),
                            text=f"schräg {dez(float(d['schwenk']))}° in der STEP: ohne 3D an der Innenkante 90°",
                            schwenk=round(float(d["schwenk"]), 2))
            if d.get("waende"):
                k["waende"] = list(d["waende"])
        elif art == "Bohrung" and d.get("durchmesser") and (dbr := _stutzen_zeile(d, m, mform, ma, mb, r_mess, s_von)) \
                and _stutzen_bohrung(dbr, umriss, float(d["durchmesser"]), mkasten) is None:
            # Loch für ein abgehendes Rohr (Stutzen): Durchbruch wie in der STEP, im Editor änderbar (Patrick 31.10.2026)
            k.update(dbr)
            if mp and _z(d, "dicke") > 0:     # Materialdicke an der Kontur (Laserzeit)
                k["dicke"] = round(_z(d, "dicke"), 2)
            if mp:
                k["messprofil"] = mp
            eing["konturen"].append(k)
            continue
        elif art == "Bohrung" and d.get("durchmesser"):
            k.update(art="Bohrung", d=float(d["durchmesser"]))
            schraeg = float(d.get("schraeg") or 0)
            if umriss and mform == "Rundrohr" and schraeg < SCHRAEG_3D and \
                    _kreis_abweichung(umriss, float(d["durchmesser"])) > GRUNDFORM_TOL:
                # große rechtwinklige Bohrung im Rundrohr (Patrick 16.11.2026): abgewickelt kein Kreis (Ø 48 im
                # Rohr 88,9: 1,1 mm daneben) – Umriss wie STEP, solange Maße wie gemessen bleiben
                k["umriss"] = umriss
            if d3 and schraeg >= SCHRAEG_3D:
                if d.get("neigung_l") is not None:
                    k.update(d3=True, neigung_l=round(float(d["neigung_l"]), 1),
                             neigung_q=round(float(d.get("neigung_q") or 0), 1))
                    if umriss and mform == "Rundrohr":
                        # schräge Bohrung im Rundrohr (z. B. außermittig, Patrick 31.10.2026): abgewickelt keine
                        # Ellipse um die Mitte – gemessener Umriss, solange Maße und Neigung bleiben (0,2 mm)
                        k["umriss"] = umriss
                else:                       # Messung vor STEP-JSON 1.5: Richtung unbekannt
                    k.update(d3=True, neigung_l=round(schraeg, 1), text=f"schräg {schraeg:g}°, 3D prüfen")
        elif art == "Fließloch":
            k.update(art="Flowdrill", d=float(d["durchmesser"]))
        elif art == "Senkung" and d.get("durchmesser") and d.get("senk_durchmesser"):
            k.update(art="Senkung", d=float(d["durchmesser"]), D=float(d["senk_durchmesser"]))
        elif art == "Langloch" and d.get("laenge") and d.get("breite"):
            k.update(art="Langloch", l=float(d["laenge"]), b=float(d["breite"]))
            if not laengs:
                k["quer"] = True
        elif art == "Ausschnitt" and offen and d.get("laenge") and d.get("breite") and _umfang_form(d):
            # offenes Profil: Ausschnitt ohne Umriss, dessen Schnittlänge genau ein Rechteck bzw. Langloch ergibt
            lg, br = float(d["laenge"]), float(d["breite"])
            if _umfang_form(d) == "Langloch":
                k.update(art="Langloch", l=lg, b=br)
                if not laengs:
                    k["quer"] = True
            else:
                k.update(art="Rechteck", b=lg if laengs else br, h=br if laengs else lg, r=0)
        elif art == "Rechteckausschnitt" and d.get("laenge") and d.get("breite"):
            lg, br = float(d["laenge"]), float(d["breite"])
            k.update(art="Rechteck", b=lg if laengs else br, h=br if laengs else lg, r=eck_r)
        else:
            k.update(art="sonstige Kontur", laenge=k["gemessen"], huelle=k.get("huelle_gemessen"))
        if umriss and mform == "Rundrohr" and d.get("winkel") is not None:
            k["seite"] = round(float(d["winkel"]) % 360, 1)
        elif umriss and mkasten and d.get("u") is not None:      # über Ecken: Mitte aus der Umfangsposition
            seite, q = _kasten_seite(s_von(d["u"]), mbreit, mschmal)
            if abs(q) > 0.05:
                k["q"] = q
            if seite != "oben":
                k["seite"] = seite
        elif form == "Rundrohr" and d.get("winkel") is not None:
            k["seite"] = round(float(d["winkel"]) % 360, 1)
        elif form == vieleckprofile.FORM and mform == vieleckprofile.FORM and d.get("winkel") is not None:
            seite, q = _huelle_seite(d["winkel"], breit or mbreit, schmal or mschmal)     # Q2: Lage auf der Hülle
            if abs(q) > 0.05:
                k["q"] = q
            if seite != "oben":
                k["seite"] = seite
        elif kasten and d.get("seite") in SEITE_KASTEN:
            seite = SEITE_KASTEN[d["seite"]]
            breite_f = breit if seite in ("oben", "unten") else schmal
            q = _versatz_quer(d, seite, breit, schmal)
            if q is not None and abs(q) <= breite_f / 2 + 1e-6 and abs(q) > 0.05:
                k["q"] = round(q, 1)
            if seite != "oben":
                k["seite"] = seite
        elif offen and isinstance(d.get("querlage"), dict) and d["querlage"].get("x") is not None:
            k["seite"], q = offen(d["querlage"]["x"], d["querlage"].get("y"))
            if abs(q) > 0.05:
                k["q"] = round(q, 1)
            if k.get("art") in ("Langloch", "Rechteck") and d.get("zuege") and d.get("laenge") and d.get("breite"):
                # Grundform nur aus Hüllmaß und Schnittlänge: gegen den gemessenen Umriss prüfen (Patrick 03.11.2026:
                # ein Sechskant hatte die Schnittlänge eines Langlochs und wurde eines, 0,6 mm daneben)
                um_ = _offen_umriss(d, k, offen, _z(m, "wandstaerke") or _wand(m))
                um_ = um_[0] if um_ and not um_[1] else None
                if um_:     # um die eigene Mitte (der Lauf kann auf der Gegenseite der Wand liegen)
                    mx_ = (max(p_[0] for p_ in um_) + min(p_[0] for p_ in um_)) / 2
                    my_ = (max(p_[1] for p_ in um_) + min(p_[1] for p_ in um_)) / 2
                    um_ = [(p_[0] - mx_, p_[1] - my_) for p_ in um_]
                if um_ and _grundform_abweichung(
                        um_, "Langloch" if k["art"] == "Langloch" else "Rechteckausschnitt", float(d["laenge"]),
                        float(d["breite"]), laengs) > GRUNDFORM_TOL:
                    for x_ in ("l", "b", "h", "r", "quer"):
                        k.pop(x_, None)
                    k.update(art="sonstige Kontur", laenge=k["gemessen"], huelle=k.get("huelle_gemessen"))
            if k.get("art") == "sonstige Kontur" and d.get("zuege"):
                # Ausschnitt ohne Grundform (Kerbe im Schenkel, V-Ausschnitt, Patrick 28.10.2026): echter Umriss wie
                # in der STEP statt eines Kreises mit dem Hüllmaß
                um_ = _offen_umriss(d, k, offen, _z(m, "wandstaerke") or _wand(m))
                if um_:
                    k.update(art="Sonderkontur", umriss=um_[0])
                    if um_[1]:
                        k["muendung"] = um_[1]
                    elif fe_ := form_erkennung.erkennen(um_[0]):    # geschlossen: Form beschreiben
                        k["form_erkannt"] = fe_
                        k.setdefault("text", form_erkennung.text(k))
                    if um_[2] > 0.05:
                        k["text"] = "Teil der Kontur auf der Abkantung: nicht gezeichnet, Länge gemessen"
        if mp and _z(d, "dicke") > 0:     # Materialdicke an der Kontur (Laserzeit)
            k["dicke"] = round(_z(d, "dicke"), 2)
        if mp:
            k["messprofil"] = mp
        eing["konturen"].append(k)
    rest = _z(m, "gravur") - gravur_zeilen      # Gravur ohne eigene Zeile (z. B. Anbauteile) nur als Länge
    if rest > 0.05:
        eing["gravur"] = round(rest, 1)
    if eing.get("stege_virtuell"):
        _laengsschnitte_zeigen(eing)
    return eing if (eing["konturen"] or eing["a"] or eing["b"]) else None


GRUNDFORM_TOL = 0.05     # mm: so weit darf der gemessene Umriss von Langloch/Rechteck/Bohrung abweichen
# Die Messung dünnt den Umriss auf 0,05 mm aus und rundet auf 0,01 mm (step_geometrie._umriss_uv): die Punkte liegen
# auf der Kante, die Sehnen dazwischen bis 0,05 mm innen; an Bögen, die die Messung als Sehnenzug abtastet (Kasten
# mit Eckradius), liegen auch Punkte bis 0,05 + Rundung innen. Ein exaktes Langloch aus dem eigenen STEP-Export kam
# so auf 0,049 bis 0,054 mm und wurde zufällig zur Sonderkontur (Rundreise J2, 16.12.2026). Darum zählt beim Abstand
# der Sollform zum Umriss die Ausdünnung nicht mit und beim Abstand des Umrisses zur Sollform die Rundung
# (UMRISS_RUNDUNG) nicht – nur auf der ebenen Wand eines Kastenprofils.
# Am Rundrohr bleibt es streng: ein parallel geschnittenes Langloch ist dort abgewickelt kein Langloch und braucht als
# Sonderkontur die Länge an der Innenkante (2D-Schnitt, Patrick 26.10.2026).
UMRISS_AUSDUENNUNG = 0.055
UMRISS_RUNDUNG = 0.01


def _bohrung_ellipse(d, schraeg):
    """Wie weit die Außenkante einer um schraeg [°] gegen die Wandnormale geneigten Bohrung Ø d vom Kreis abweicht
    [mm]: große Halbachse d/2 / cos(schraeg) gegen d/2."""
    c = math.cos(math.radians(min(abs(schraeg), 89.0)))
    return d / 2 * (1 / c - 1)


def _grundform_abweichung(umriss, art, lg, br, laengs, schritt=0.5, r=0.0, ausduennung=0.0):
    """Größter Abstand zwischen dem gemessenen Umriss [[dx längs, ds am Umfang]] (um die Mitte) und dem Langloch bzw.
    Rechteck lg × br (Eckradius r) der Abwicklung, in beide Richtungen [mm]. laengs: Längsrichtung entlang der
    Rohrachse. ausduennung: so viel darf die Sollform vom ausgedünnten Umriss abliegen (UMRISS_AUSDUENNUNG, nur
    ebene Wand); dann zählt auch die Rundung der Messpunkte (UMRISS_RUNDUNG) nicht mit."""
    a, b = (lg / 2, br / 2) if laengs else (br / 2, lg / 2)      # Halbmaße in dx, ds
    pts = [(float(x), float(y)) for x, y in umriss]
    if art == "Langloch" or r > 0:
        r = min(a, b) if art == "Langloch" else min(r, a, b)
        hx, hy = a - r, b - r

        def abst(x, y):
            ux, uy = abs(x) - hx, abs(y) - hy
            if ux > 0 and uy > 0 or art == "Langloch":
                return abs(math.hypot(max(ux, 0.0), max(uy, 0.0)) - r)
            return abs(max(ux, uy) - r)                          # an den geraden Kanten des Rechtecks
        n = max(16, int(4 * (hx + hy + math.pi * r / 2) / schritt))
        soll = []
        for i in range(n):
            t = 2 * math.pi * i / n
            cx, cy = math.cos(t), math.sin(t)
            soll.append((math.copysign(hx, cx) + r * cx, math.copysign(hy, cy) + r * cy))
    else:
        def abst(x, y):
            dx, dy = abs(x) - a, abs(y) - b
            return math.hypot(max(dx, 0), max(dy, 0)) if dx > 0 or dy > 0 else -max(dx, dy)
        ecken = [(-a, -b), (a, -b), (a, b), (-a, b)]
        soll = []
        for i, (x0, y0) in enumerate(ecken):
            x1, y1 = ecken[(i + 1) % 4]
            n = max(1, int(math.hypot(x1 - x0, y1 - y0) / schritt))
            soll += [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) for k in range(n)]
    hin = max(abst(x, y) for x, y in pts) - (UMRISS_RUNDUNG if ausduennung > 0 else 0.0)

    # Strecken des Umrisses einmal vorbereiten und je Sollpunkt nur Abstandsquadrate vergleichen (Supportpaket
    # Patrick 18.11.2026: Übernehmen von 26 Rohren mit vielen Konturen verbrachte hier die meiste Zeit); gleicher
    # kleinster Abstand
    zuege = []
    for i, (x0, y0) in enumerate(pts):
        x1, y1 = pts[(i + 1) % len(pts)]
        vx, vy = x1 - x0, y1 - y0
        lq = vx * vx + vy * vy
        zuege.append((x0, y0, vx, vy, lq if lq >= 1e-12 else 0.0))

    def zum_zug(x, y):
        best = math.inf
        for x0, y0, vx, vy, lq in zuege:
            px, py = x - x0, y - y0
            if lq:
                f = (px * vx + py * vy) / lq
                if f > 0.0:
                    if f > 1.0:
                        f = 1.0
                    px -= f * vx
                    py -= f * vy
            q = px * px + py * py
            if q < best:
                best = q
        return math.sqrt(best)
    return max(hin, max(zum_zug(x, y) for x, y in soll) - ausduennung)


def _stutzen_bohrung(dbr, umriss, d, kasten):
    """Stutzen-Durchbruch (dbr aus _stutzen_zeile), der eine normale Bohrung ist (Patrick 16.11.2026: Anschlussrohre
    wurden im Teil angezeigt statt als Bohrung): rechtwinklig, im Rundrohr mittig (Achse durch die Rohrmitte), im
    Quadrat-/Rechteckrohr ganz auf einer ebenen Fläche (Umriss ein Kreis). Dann True – die Zeile wird eine Bohrung
    mit dem Umriss der STEP –, sonst None (bleibt Durchbruch mit Gegenrohr: schräg, versetzt, über die Rundung)."""
    if not umriss or abs(_f0(dbr.get("winkel"))) >= 0.5:
        return None
    if kasten:
        return True if _kreis_abweichung(umriss, d, UMRISS_AUSDUENNUNG) <= GRUNDFORM_TOL else None
    return True if abs(_f0(dbr.get("versatz"))) < 0.1 else None


def _f0(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _kreis_abweichung(umriss, d, ausduennung=0.0):
    """Größter Abstand des gemessenen Umrisses [[dx, ds]] (um die Mitte) vom Kreis Ø d [mm], beide Richtungen
    (Lücken zwischen den Umrisspunkten über den Kreis gezählt). ausduennung wie bei _grundform_abweichung (nur ebene
    Wand eines Kastenprofils): Lücken bis zur Ausdünnung und die Rundung der Punkte zählen nicht."""
    pts = [(float(x), float(y)) for x, y in umriss]
    if len(pts) < 3:
        return 0.0
    r = d / 2
    hin = max(abs(math.hypot(x, y) - r) for x, y in pts) - (UMRISS_RUNDUNG if ausduennung > 0 else 0.0)
    winkel = sorted(math.atan2(y, x) for x, y in pts)
    luecke = max([b - a for a, b in zip(winkel, winkel[1:])] + [winkel[0] + 2 * math.pi - winkel[-1]])
    return max(hin, r * (1 - math.cos(min(luecke, math.pi) / 2)) - ausduennung)


def _eckradius(d):
    """Eckradius eines Rechteckausschnitts aus Hüllmaßen und Schnittlänge: 2 · (L + B) − (8 − 2π) · r [mm]."""
    lg, br, sl = float(d["laenge"]), float(d["breite"]), float(d.get("schnittlaenge") or 0)
    r = (2 * (lg + br) - sl) / (8 - 2 * math.pi) if sl else 0.0
    return min(r, lg / 2, br / 2) if r > 0.2 else 0.0


def _umfang_form(d, tol=0.01):
    """Ausschnitt eines offenen Profils (nur Hüllmaße gemessen): 'Rechteck', wenn die Schnittlänge auf 1 % gleich
    2 · (Länge + Breite) ist, 'Langloch' bei 2 · (Länge − Breite) + π · Breite, sonst None (bleibt sonstige Kontur).
    Passen beide (sehr schlankes Loch), gilt die genauere."""
    lg, br, sl = float(d["laenge"]), float(d["breite"]), float(d.get("schnittlaenge") or 0)
    passend = [(abs(sl - soll) / soll, form) for form, soll in (("Rechteck", 2 * (lg + br)),
                                                                ("Langloch", 2 * (lg - br) + math.pi * br))
               if soll > 0 and abs(sl - soll) <= tol * soll]
    return min(passend)[1] if passend else None


def _laengsschnitte_zeigen(eing):
    """Virtuelles Bauteil (Winkel aus größerem Profil): die Längsschnitte zwischen den Stegen sind gemessene
    „sonstige Konturen“ ohne Umriss – die Skizze zeichnete sie als Kreis mit dem Hüllmaß (größer als das Teil). Umriss
    als Rechteck: Länge = Hüllmaß, Breite = weggeschnittener Schenkel ≈ (Schnittlänge − Hüllmaß) / 2. Nur Anzeige,
    gerechnet wird weiter mit der gemessenen Länge."""
    lg = _z(eing, "l_step")
    for k in eing["konturen"]:
        h, s_ = _z(k, "huelle_gemessen"), _z(k, "gemessen")
        if k.get("art") != "sonstige Kontur" or k.get("umriss") or not lg or h < 0.5 * lg or s_ <= h:
            continue
        b2, h2 = max((s_ - h) / 2, 1.0) / 2, h / 2
        k["umriss"] = [[-h2, -b2], [h2, -b2], [h2, b2], [-h2, b2]]
        k.setdefault("text", "Längsschnitt (Steg 2 mm an den Enden)")


def konturen_enden(m):
    """Anfangs- und Endschnitt als [('A' bzw. 'E', Hüllmaß, Schnittweg)] für die Konturklassen; fehlt das Hüllmaß
    (Messung einer älteren STEP-Import.exe), bleiben die Enden ohne Klasse und laufen mit Vorschub groß."""
    out = []
    for art, laenge, huelle in (("A", "ende_a", "ende_a_huelle"), ("E", "ende_b", "ende_b_huelle")):
        if _z(m, laenge) > 0 and _z(m, huelle) > 0:
            out.append((art, _z(m, huelle), _z(m, laenge)))
    return out


def _wand(m):
    """Wand- bzw. Blechdicke eines gemessenen Teils (Flachstahl: Dicke = Abmessung B der Messung)."""
    return _z(m, "abm_b") if m.get("profilform") == "Flachstahl" else _z(m, "wandstaerke")


def wand_max(m):
    """Größte gemessene Wandstärke für die Schneidzeit (Profil neu aus dem STEP-Import): Flanschdicke bei Trägern
    und T-Profilen, sonst die dickste Einzelmessung der Wand; None, wenn sie nicht dicker als die Wandstärke ist."""
    werte = [_z(m, "flanschdicke")]
    for teil in (m.get("wand_messungen") or "").split("|"):
        f = teil.split(":")
        if len(f) >= 4:
            try:
                werte.append(float(f[3]))
            except ValueError:
                pass
    w = max(werte)
    return round(w, 2) if w > _wand(m) + 0.05 else None


def profil_abweichung(m, pr):
    """Weicht der gemessene Querschnitt vom gewählten Profil ab (Patrick 22.10.2026)? Maße ±0,3 mm, Wand ±0,15 mm,
    Fläche ±1,5 %: 'WARNUNG: STEP … ↔ Profil …' mit beiden Werten, sonst None."""
    if not pr:
        return None
    from .schneidweg import _masse
    from .stammdaten import flaeche_wirksam
    form = m.get("profilform")
    ist, soll = _masse(form, *profil_masse(m)), _masse(form, pr.get("a"), pr.get("b"))
    fl_ist, fl_soll = _z(m, "flaeche"), flaeche_wirksam(pr) or 0
    wand_ist, wand_soll = _wand(m), float(pr.get("wand") or 0)
    abweichend = any(abs(x - y) > TOL_MASS for x, y in zip(ist, soll)) or \
        (form != "Flachstahl" and abs(wand_ist - wand_soll) > 0.15) or \
        (fl_ist > 0 and fl_soll > 0 and abs(fl_ist - fl_soll) > 0.015 * fl_soll)
    if not abweichend:
        return None
    t = lambda masse, w, fl: (" × ".join(dez(round(x, 1)) for x in masse) + (f" × {dez(round(w, 2))}" if w else "")
                              + f" mm, Fläche {dez(round(fl, 1))} mm²")
    return f"WARNUNG: STEP weicht vom gewählten Profil ab: STEP {t(ist, wand_ist, fl_ist)} ↔ Profil " \
           f"{pr.get('profil_id') or ''} {t(soll, wand_soll, fl_soll)}".replace("  ", " ")


def enden_neu(m, pr, rechner):
    """Anfangs- und Endschnitt für das Profil der Position neu (Patrick 22.10.2026): gilt die gemessene Länge nicht
    für das Profil (anderes Profil als gemessen, RP-Profil mit doppelt gezähltem Anschlag; schneidweg.anderes_profil),
    rechnet schneidweg.ende_neu mit der gemessenen Form (gerade, Gehrung, Schrägschnitt zweiachsig, 3D-Ende).
    Ergebnis dict(laengen {a/b: mm}, differenz (neu − gemessen, für den Schneidweg), hinweise) oder None."""
    from .schneidweg import anderes_profil, ende_neu
    if not pr or not rechner:
        return None
    pr = dict(pr, profil_id=pr.get("profil_id"))
    laengen, hinweise, diff = {}, [], 0.0
    for x, titel in (("a", "Anfangsschnitt"), ("b", "Endschnitt")):
        e = rechner.get(x) or {}
        if not _z(e, "gemessen") or not anderes_profil(e, pr):
            continue
        neu = ende_neu(pr, e)
        if neu is None:
            hinweise.append(f"{titel} ({e.get('form') or '?'}) nicht für das Profil rechenbar: gemessene Länge "
                            f"{dez(round(_z(e, 'gemessen'), 1))} mm übernommen, bitte prüfen")
            continue
        laengen[x] = neu[0]
        diff += neu[0] - _z(e, "gemessen")
    if laengen:
        rp = pr.get("form") == rp_profile.FORM
        hinweise.insert(0, ("RP-Profil " + str(pr.get("profil_id")) + ": Anschlag (Doppellage) einmal geschnitten, "
                            if rp else f"Enden für Profil {pr.get('profil_id')} neu gerechnet, ")
                        + f"Schneidweg {dez(round(abs(diff), 1))} mm {'kürzer' if diff < 0 else 'länger'} als gemessen")
    return dict(laengen=laengen, differenz=diff, hinweise=hinweise) if laengen or hinweise else None


def _aus_name(pid):
    """Profil aus dem Namen der Profil-ID (optimierung.profil_aus_name) oder None."""
    from .optimierung import profil_aus_name
    return profil_aus_name(pid)


def schenkel_messprofil(m):
    """Gemessener offener Querschnitt (Winkel, U, C) als dict(form, a, b, wand) für schneidweg.schenkel_kuerzen,
    auch wenn die Art im Prüfdialog auf das Rohr gestellt ist; sonst None."""
    from .schneidweg import OFFEN_SCHENKEL
    if m.get("_mess_original"):     # virtuelles Bauteil gemessen: der gezeichnete Querschnitt zählt
        m = m["_mess_original"]
    gemessen = m.get("_form_gemessen") or m.get("profilform")
    if gemessen not in OFFEN_SCHENKEL:
        return None
    return dict(form=gemessen, a=_z(m, "abm_a"), b=_z(m, "abm_b"), wand=_wand(m))


def stege_ziel(m, pr):
    """Größeres Profil für das virtuelle Bauteil (Patrick 26.10.2026: Winkel/U aus einem größeren Profil gleicher Form
    als Bauteil mit Stegen 2 mm messen, step_messung/step_schenkel): 'Form|A|B|Wand' für STEP-Import.exe --stege,
    wenn das Teil als Winkel bzw. U gemessen ist und pr dieselbe Form, größer, ist; sonst None."""
    from .schneidweg import schenkel_kuerzen
    mess = schenkel_messprofil(m)
    if not pr or not mess or mess["form"] not in ("L-Profil", "U-Profil") or pr.get("form") != mess["form"]:
        return None
    k = schenkel_kuerzen(mess, pr, _z(m, "laenge"))
    if not k or not k["schnitte"]:
        return None
    return "|".join([mess["form"]] + [f"{float(pr.get(x) or 0):g}" for x in ("a", "b", "wand")])


def virtuell_einsetzen(m, neu):
    """Messwerte des virtuellen Bauteils (neu, gleiche Datei und Körper) in m übernehmen; was der Prüfdialog gesetzt
    hat (Schlüssel mit _), Artikel und Bezeichnung bleiben. True, wenn neu wirklich mit Stegen gemessen ist."""
    if "stege=virtuell" not in (neu.get("sicherheit") or ""):
        return False
    m["_mess_original"] = {k_: m.get(k_) for k_ in ("profilform", "abm_a", "abm_b", "wandstaerke", "laenge")}
    for k_, v in neu.items():
        if k_ not in ("artikel", "datei", "koerper") and not k_.startswith("_"):
            m[k_] = v
    if neu.get("_netz"):
        m["_netz"] = neu["_netz"]
    m.pop("_form_gemessen", None)
    return True


MEHRTEILIG_HINWEIS = "Mehrere Teile in einem Körper?"
ROHR_BLECH_HINWEIS = "Rohr mit angeschweißtem Blech"      # L1, wie step_arten.ROHR_BLECH_HINWEIS
NOCH_IN_MESSUNG = "Messung läuft noch"          # step_messen.NOCH_IN_MESSUNG (Vorschlag N4)


def noch_in_messung(m):
    """Platzhalter eines langsamen Körpers im Zwischenstand der Messung (rückt nach, nachmessung.einsetzen). Auch ein
    von Hand nachgetragener Platzhalter (_original) zählt: seine Länge kommt nur aus dem Hüllmaß, Bohrungen und
    Konturen fehlen noch."""
    return NOCH_IN_MESSUNG in (m.get("hinweise") or "") \
        or NOCH_IN_MESSUNG in ((m.get("_original") or {}).get("hinweise") or "")


def ohne_nachmessung(messwerte):
    """Fehler 24.11.2026 (Patrick: „Rohr mit 30 Bohrungen dauerte nur 2 Sekunden“): wird ohne die langsamen Teile
    übernommen, darf kein halbfertiges Teil ins Angebot. Platzhalter „Messung läuft noch“ (auch von Hand
    nachgetragene) werden zurückgesetzt und abgewählt; sie stehen nur im Bericht. Ergebnis: ihre Artikelnummern."""
    weg = []
    for m in messwerte:
        if not noch_in_messung(m):
            continue
        if m.get("_original"):
            von_hand_zuruecknehmen(m)
        m["_uebernehmen"] = False
        weg.append(str(m.get("artikel") or m.get("datei") or ""))
    return weg
AUFGETEILT_BEHALTEN = ("_pfad", "_stueck", "_werkstoff", "_zusatz", "_saetze", "datei", "pfad", "knoten", "struktur")


def mehrteilig_koerper(m):
    """True, wenn die Messung den Körper als „mehrere Teile in einem Körper“ gelb markiert hat (Aufteilen möglich)."""
    return MEHRTEILIG_HINWEIS in (m.get("hinweise") or "") and bool(m.get("_pfad")) and not m.get("fehler")


def aufgeteilt(m, neue, namen):
    """Vorschlag N3: Messwerte der getrennten Teile (neue, je Teil eine Zeile der Messung, namen = Name je Teil wie
    „Mutter SW 36“ bzw. „Grundteil“) an die Stelle des Körpers m: gleiche Datei und Stelle im Strukturbaum, Körper
    „7.1“, „7.2“ …, Bauteilname mit Zusatz, Stückzahl/Werkstoff/Zusatzarbeiten aus dem Prüfdialog. Das Grundteil
    behält die Artikelnummer, die Anbauten bekommen -1, -2 … Ergebnis: Liste der Messwerte."""
    out, j = [], 0
    basis = str(m.get("bauteil") or m.get("artikel") or "Teil").split(":")[0].strip()
    for n, name in zip(neue, namen):
        n = dict(n)
        for k_ in AUFGETEILT_BEHALTEN:
            if k_ in m:
                n[k_] = m[k_]
        n["koerper"] = f"{m.get('koerper')}.{len(out) + 1}"
        if name in ("Grundteil", "Grundteil 1", "Rohr"):        # L1: Rohr mit Blech, das Rohr ist das Grundteil
            n["artikel"] = m.get("artikel")
        else:
            j += 1
            n["artikel"] = f"{m.get('artikel')}-{j}"
        n["_artikel_gemessen"] = n["artikel"]
        n["bauteil"] = f"{basis} – {name}"
        n["_aufgeteilt_aus"] = m.get("artikel") or ""
        if not name.startswith(("Grundteil", "Bolzen", "Rohr", "Blech", "Anbauteil")):     # abgetrennte Mutter/Schraube/Kugel: Normteil
            from . import drehfraes
            art = (drehfraes.daten(n) or {}).get("normteil")
            n["_normteil"] = art or name.split()[0]
            if not art:                             # von der Messung nicht erkannt: Name aus dem Aufteilen
                n["_normteil_bezeichnung"] = name
        elif name.startswith("Bolzen"):             # M5: mit Gewinde Normteil, glatt bleibt es Drehteil/Rundstahl
            from . import drehfraes
            d = drehfraes.daten(n) or {}
            if d.get("normteil") or any("gewinde" in str(x).lower() for x in d.get("merkmale") or ()):
                n["_normteil"] = d.get("normteil") or "Gewindebolzen"
                n["_normteil_bezeichnung"] = name.replace("Bolzen", "Gewindebolzen", 1)
        out.append(n)
    return out


def aufteilen_ergebnis(m, ausgabe, netze):
    """Ergebnis von STEP-Import --aufteilen (Messwerte in ausgabe, Namen der Teile in <ausgabe>.teile.json, Netze im
    Ordner netze) für den Körper m: Liste der Messwerte der Teile (aufgeteilt) oder None (nichts zu trennen)."""
    import json
    ausgabe = Path(ausgabe)
    namen_datei = Path(str(ausgabe) + ".teile.json")
    if not ausgabe.exists() or not namen_datei.exists():
        return None
    roh = json.loads(namen_datei.read_text(encoding="utf-8"))
    if isinstance(roh, dict):       # Außenwand von Hand: Grund, warum nicht getrennt wurde (Paket 5)
        m["_aufteilen_fehler"] = roh.get("fehler") or ""
        return None
    namen = dict(roh)
    neue = [n for n in lade_netze(lies_messwerte(ausgabe), netze) if n.get("datei") in namen and not n.get("fehler")]
    if len(neue) < 2:
        return None
    return aufgeteilt(m, neue, [namen[n["datei"]] for n in neue])


def fenster_neu(m, pr):
    """Offen gezeichnetes Rohr aus dem Rohr mit Ringen (step_offenes_rohr), im Prüfdialog ein anderes Rohr gewählt
    (Patrick 25.10.2026: „einfach das Rohr ändern, z. B. von 60x30x4 auf 70x30x4“): das Fenster über der offenen Seite
    wird so viel breiter bzw. schmaler wie die Seite des Rohrs (Rundrohr: Bogen mit dem Durchmesser), sein Schnitt um
    das Doppelte. Die Enden rechnet enden_neu. Ergebnis (Unterschied im Schneidweg mm, Hinweis) oder None.
    Offenes Profil (Winkel, U, C), für das von Hand ein Rohr gewählt ist (Patrick: „Winkel 33x30x6 gab es nur als
    60x40x6“): aus dem Rohr mit je einem Ring 2 mm an den Enden, dazwischen alles ausgeschnitten, was nicht zum
    Profil gehört – Fenster = zwei Längsschnitte an den Schenkelenden + je Ring der freie Umfang (Rohrumfang −
    belegter Umfang des Profils). Beides rechnet schneidweg.schenkel_kuerzen (gleich im Rohr-Editor und beim
    Profilwechsel in der Positionstabelle)."""
    from .schneidweg import schenkel_kuerzen
    mess = schenkel_messprofil(m) if "stege=virtuell" not in (m.get("sicherheit") or "") else None
    if pr and mess and (pr.get("form") == mess["form"] or not rohr_geschlossen(m)):
        k = schenkel_kuerzen(mess, pr, _z(m, "laenge"))
        return (k["schnitt"], k["text"]) if k else None
    if not pr or not _stege(m):
        return None
    try:
        os_ = json.loads(m.get("offene_seite") or "null") or {}
    except ValueError:
        return None
    breite, form, d = float(os_.get("breite") or 0), m.get("profilform"), _wand(m)
    if not os_.get("steg") or breite <= 0:
        return None
    if form == "Rundrohr":
        alt, neu = _z(m, "abm_a"), float(pr.get("a") or 0)
        if alt <= 0 or neu <= 0 or abs(neu - alt) < 0.05:
            return None
        diff = 2 * breite * (neu / alt - 1)
    elif form in ("Quadratrohr", "Rechteckrohr"):
        a, b = _z(m, "abm_a"), _z(m, "abm_b") or _z(m, "abm_a")
        pa = float(pr.get("a") or 0)
        pb = float(pr.get("b") or 0) or pa
        pa, pb = max(pa, pb), min(pa, pb)
        if len(os_.get("luecken") or []) != 1 or min(abs(breite + 2 * d - a), abs(breite + 2 * d - b)) > 0.5:
            return 0.0, "Offenes Rohr: Fenster für das gewählte Rohr nicht umrechenbar (Seite nur teilweise offen), " \
                        "gemessen übernommen, bitte prüfen"
        alt, neu = (a, pa) if abs(breite + 2 * d - a) <= abs(breite + 2 * d - b) else (b, pb)
        if neu <= 0 or abs(neu - alt) < 0.05:
            return None
        diff = 2 * (neu - alt)
    else:
        return None
    return diff, (f"Offenes Rohr: Fenster für Rohr {pr.get('profil_id') or ''} umgerechnet, Schneidweg "
                  f"{dez(round(abs(diff), 1))} mm {'kürzer' if diff < 0 else 'länger'}").replace("  ", " ")


def finde_rp(m, profile):
    """RP-Profil der Stammdaten zu einer Messung: die erkannte Profil-ID (Spalte normprofil), sonst per Fingerabdruck
    (Maße, Fläche, Außenkontur, Kammern) unter den RP-Profilen der Stammdaten mit bekannter Kontur (Bibliothek oder
    selbst geladen). Damit findet auch ein als Sonderprofil gemessenes Teil sein selbst geladenes RP-Profil."""
    if m.get("normprofil") in profile and (profile[m["normprofil"]].get("form") == rp_profile.FORM):
        return m["normprofil"]
    if not _z(m, "kontur_umfang"):
        return None
    eintraege = {pid: rp_profile.daten(pid) for pid, p in profile.items() if p.get("form") == rp_profile.FORM}
    treffer = rp_profile.erkennen(_z(m, "abm_a"), _z(m, "abm_b"), _z(m, "flaeche"), _z(m, "kontur_umfang"),
                                  int(_z(m, "kammern") or 1), _wand(m), {k: v for k, v in eintraege.items() if v})
    return treffer[0] if treffer else None


def wand_angenommen(m):
    """Rohr als Vollkörper gezeichnet (step_vollrohr, Supportpaket 10.12.2026): die Wandstärke steht nicht im Modell,
    die Messung hat sie nur angenommen."""
    return "vollkoerper=" in (m.get("sicherheit") or "")


def profil_masse(m):
    """(A, B) der Messung in der Bedeutung der Stammdaten: Vieleckrohr (Q2) Schlüsselweite und Seitenzahl aus dem
    Profil-Vorschlag, sonst abm_a/abm_b (bei Vieleckrohr das Hüllrechteck, für die Lage der Konturen)."""
    v = vieleckprofile.aus_messung(m)
    return v if v else (_z(m, "abm_a"), _z(m, "abm_b"))


def finde_profil(m, profile):
    form, t = m.get("profilform"), _wand(m)
    a, b = profil_masse(m)
    if form in (rp_profile.FORM, "Sonderprofil"):
        pid = finde_rp(m, profile)
        if pid or form == rp_profile.FORM:
            return pid
    if wand_angenommen(m):
        # Wand nur angenommen: Profil mit gleicher Außenabmessung und der nächstliegenden Wand (gleich weit: die dickere)
        passend = [(abs((p.get("wand") or 0) - t), -(p.get("wand") or 0), str(pid)) for pid, p in profile.items()
                   if finde_profil(dict(m, sicherheit="", wandstaerke=p.get("wand") or 0), {pid: p})]
        return min(passend)[2] if passend else None
    for pid, p in profile.items():
        if p.get("form") != form or abs((p.get("wand") or 0) - t) > TOL_MASS:
            continue
        if form == "L-Profil" and str(pid).startswith("Kant-L"):
            continue    # Kant-L ist ein Kantteil (Patrick 03.11.2026): scharfkantige L nie automatisch Kant-L
        pa, pb = p.get("a") or 0, p.get("b") or 0
        if form in ("Rundrohr", "Quadratrohr"):
            if abs(pa - a) <= TOL_MASS:
                return pid
        elif form in ("Rechteckrohr", "L-Profil") + ovalprofile.FORMEN:     # Ovalrohre: Importengine 20.11.2026
            gr, kl = max(pa, pb), min(pa, pb)
            if abs(gr - a) <= TOL_MASS and abs(kl - b) <= TOL_MASS:
                return pid
        elif form in ("U-Profil", "C-Profil", "I-/H-Träger", "T-Profil"):
            if abs(pa - a) <= TOL_MASS and abs(pb - b) <= TOL_MASS:
                return pid
        elif form == "Flachstahl":
            if abs(pa - a) <= TOL_MASS:
                return pid
        elif form == vieleckprofile.FORM:   # Schlüsselweite und gleiche Seitenzahl
            if abs(pa - a) <= TOL_MASS and vieleckprofile.seitenzahl(pb) == vieleckprofile.seitenzahl(b) > 0:
                return pid
    return None


def _blech_gewinde(p, m, gewinde, hinweise):
    """Gewinde in Blechen (Patrick 03.11.2026: „In Blechen auch Gewinde erkennen“, Entscheidung: wir schneiden sie
    selbst, € je Stück aus Einstellungen › Gewinde zusätzlich zum Blech-EK): Bohrungen mit Kernloch-Ø eines Gewindes
    werden wie beim Rohr offene Gewinde-Vorschläge im Bohrbild, bestätigt im Angebot mit „Bohrungen prüfen“; Gewinde,
    Flowdrill und Senkungen aus dem Zeichnungstext hängen sich an die passende Bohrung. Senkungen, Fließlöcher und
    Bohren übernimmt das Blech nicht (der Lieferant lasert die Kontur der STEP)."""
    bild = [z for z in bohrbild.aus_messung(dict(bohrungen=m.get("bohrungen")), gewinde) if z.get("gewinde")]
    if m.get("_zeichnung_text"):
        from . import zeichnung_hinweise as zh
        zh_liste = zh.lesen(m["_zeichnung_text"])
        hinweise.extend(zh.bohrbild_abgleich(bild, zh_liste, m, gewinde, m.get("_zeichnung_quelle") or "Zeichnung"))
        p["_zeichnung_text"], p["_zeichnung_quelle"] = m["_zeichnung_text"], m.get("_zeichnung_quelle")
        p["_reiben"] = zh.reiben_anzahl(zh_liste) or None      # GEO-010: Bohrungen mit Passung
    p["bohrungen"] = bohrungen_text(m.get("bohrungen")) or None
    if not bild:
        return
    p.update(bohrbild=bohrbild.schreiben(bild), gewinde_vorschlag=bohrbild.vorschlag_text(bild) or None)
    hinweise.append(f"Gewinde-Vorschlag {bohrbild.text(bild)}: im Angebot mit 'Bohrungen prüfen' bestätigen "
                    "(€ je Stück, zusätzlich zum Blech-EK)")


def profil_vorschlag(m, profile):
    """Profil-ID für ein gemessenes Teil: passendes Profil der Stammdaten, sonst der Vorschlag der Messung."""
    return finde_profil(m, profile) or m.get("profil_id_vorschlag") or None


# Profilformen, die die Messung erkennt, das Programm aber nicht kalkuliert. U-, C-, L-Profile und Flachstahl
# werden seit 20.10.2026 kalkuliert (Patrick: Plan Frage 2 b), I-/H-Träger und T-Profile ebenfalls (Plan "Profile
# und Bleche", Frage 2 a); Vollmaterial und nicht erkannte offene Profile nicht.
# Bleche (STEP-Messung seit 20.10.2026) sind keine Rohrlaserteile: sie werden nie als Profil übernommen.
BLECHE = ("Blech", "Blech gekantet")
GRAVURKOERPER = "Gravurkörper"      # Schrift/Markierung als eigener Körper: Gravur des Rohrs (step_gravurkoerper)
NAHTKOERPER = "Schweißnaht (Körper)"    # Schweißnaht als eigener Körper: kein Teil (step_nahtkoerper)
GEWINDEFLAECHE = "Gewindedarstellung"   # dargestelltes Gewinde als offene Fläche: kein Teil (Supportpaket 03.12.)
DREHFRAES = ("Drehteil", "Frästeil")     # Zukaufteile aus dem STEP (drehfraes.py, Patrick 03.11.2026), nie gelasert
NICHT_KALKULIERT = ("Vierkantstahl", "Rundstahl", "offenes Sonderprofil", "Verbundkern", GRAVURKOERPER, NAHTKOERPER,
                    GEWINDEFLAECHE) + BLECHE + \
    DREHFRAES
MIT_B = ("Rechteckrohr", "U-Profil", "C-Profil", "L-Profil", "I-/H-Träger", "T-Profil", rp_profile.FORM,
         vieleckprofile.FORM) + \
    ovalprofile.FORMEN      # Formen mit Abmessung B


def blech(m):
    """Blechdaten eines gemessenen Teils (Spalte 'blech' der Messung, JSON) oder None."""
    import json
    if m.get("profilform") not in BLECHE or not m.get("blech"):
        return None
    try:
        return json.loads(m["blech"])
    except ValueError:
        return None


BLECH_NETZ_ARTEN = ("A", "I", "EA", "EB", "N", "EW", "EO", "UW", "UO", "ES")


def netz_der_art(m):
    """Netz der 3D-Ansicht im Prüfdialog passend zur Art (Patrick 03.11.2026: eine Umstellung in der Spalte Art muss
    man auch im 3D sehen): Bleche und Kantteile ganz blau ('KB', Zukauf, ohne Anfangs-/Endschnitt), Innenkonturen
    und Gravur bleiben; Rohre und Profile wie gemessen. Ergebnis: Netz (dict/Bytes) oder None."""
    netz = m.get("_netz")
    df = m.get("profilform") in DREHFRAES       # Dreh-/Frästeil ganz goldgelb 'KD' (Patrick 04.11.2026)
    if not netz or (m.get("profilform") not in BLECHE and not df):
        return netz
    from .netz_daten import entpacken
    n = entpacken(bytes(netz)) if isinstance(netz, (bytes, bytearray, memoryview)) else netz
    if not n or not n.get("t"):
        return netz
    t, tf = {}, {}
    voll = "KD" if df else "KB"
    alt_tf = n.get("tf") if isinstance(n.get("tf"), dict) else None
    for art, idx in n["t"].items():
        neu = voll if df or art in BLECH_NETZ_ARTEN else art
        t.setdefault(neu, []).extend(idx)
        if alt_tf is not None:                  # Flächenkatalog (Messplan M3) mit den Dreiecken umsortieren
            nrn = alt_tf.get(art)
            if nrn is None or len(nrn) != len(idx) // 3:
                alt_tf = None
            else:
                tf.setdefault(neu, []).extend(nrn)
    out = dict(n, t=t, l={a: z for a, z in (n.get("l") or {}).items() if not df and a not in BLECH_NETZ_ARTEN})
    if alt_tf is not None and "fk" in n:
        out["tf"] = tf
    else:
        out.pop("tf", None)
        out.pop("fk", None)
    return out


def alternative(m):
    """Grenzfall Flachstahl/Blech bzw. Profil/Kantteil: Messwerte des Teils in der anderen Art (Spalte
    'alternative', JSON {Spalte: Wert}) oder None."""
    import json
    try:
        return json.loads(m["alternative"]) if m.get("alternative") else None
    except ValueError:
        return None


def anbauteile(m):
    """Anbauteile der Messung (Spalte 'anbauteile', JSON-Liste, ab STEP-Import 0.8.5) oder []."""
    try:
        return json.loads(m.get("anbauteile") or "[]")
    except ValueError:
        return []


def anbau_text(m):
    """Kurztext der Anbauteile für den Prüfdialog, z. B. 'Anbauteile (nicht gelasert): Bolzen bei z 300 mm 0°,
    Gravur 20 mm …' oder ''."""
    liste = anbauteile(m)
    if not liste:
        return ""
    teile = []
    for a in liste:
        lage = a.get("seite") or (f"{dez(a['winkel'])}°" if a.get("winkel") is not None else "")
        z = f"z {dez(a['z'])} mm" if a.get("z") is not None else ""
        teile.append(" ".join(x for x in (a.get("art") or "", z, lage, "(prüfen)" if a.get("vertrauen") == "prüfen"
                                          else "") if x)
                     + (f" ({a['quelle']})" if str(a.get("quelle", "")).startswith("Körper") else ""))
    try:
        tr = json.loads(m.get("trennung") or "null") or {}
    except ValueError:
        tr = {}
    ohne = tr.get("ohne_trennung") or {}
    return (f"Anbauteile (nicht gelasert, abgetrennt): {'; '.join(teile)} – Gravur {dez(_z(m, 'gravur_anbau'))} mm"
            + (f" · ohne Trennung gemessen: {ohne.get('profil_id') or 'nicht messbar'}, Länge {dez(ohne.get('laenge'))}"
               f" mm, Schneidweg {dez(ohne.get('schneidweg'))} mm" if ohne else ""))


def art_text(m, gegen=None):
    """Bauteilart für die Auswahl im Prüfdialog, z. B. 'Flachstahl', 'Blech', 'L-Profil', 'Kantteil (Blech gekantet)'.
    Bei Anbauteilen mit dem Zusatz 'Anbauteile abgetrennt' bzw. (gegen = die andere Messung hat sie abgetrennt)
    'ohne Trennung'."""
    form = m.get("profilform") or ""
    zusatz = " – Anbauteile abgetrennt" if m.get("trennung") else \
        " – ohne Trennung" if gegen is not None and gegen.get("trennung") and form not in DREHFRAES else ""
    if rohr_geschlossen(m) and schalen_gewaehlt(m):
        zusatz += f" – {schalen(m)['je_umfang']} Schalen je Umfang (ganz freigeschnitten)"
    elif rohr_geschlossen(m):
        zusatz += " – Ringe an den Enden (aus dem Rohr)" if _stege(m) else " – Spalt geschlossen"
    elif gegen is not None and rohr_geschlossen(gegen):
        zusatz += " – offen (ohne Ringe)" if _stege(gegen) else " – mit Spalt (nicht geschlossen)"
    return (("Kantteil (Blech gekantet)" if form == "Blech gekantet" else form) + zusatz
            + (" – Ersatzwerte" if m.get("ersatz") == "1" else ""))


def ohne_trennung_text(m):
    """Kurztext der Messung ohne Trennung (Teil mit abgetrennten Anbauteilen), z. B. 'Sonderprofil, Länge 1008 mm,
    Schneidweg 2280 mm', oder None (keine Trennung oder ohne Trennung nicht messbar)."""
    alt = alternative(m)
    if not m.get("trennung") or not alt or alt.get("trennung"):
        return None
    return (f"{alt.get('profilform') or ''} {alt.get('profil_id_vorschlag') or ''}".strip()
            + f", Länge {dez(_z(alt, 'laenge'))} mm, Schneidweg {dez(_z(alt, 'schneidweg'))} mm")


def anbau_von(messwerte):
    """Körper einer Baugruppe, die als eigener Körper an ein Rohr geschweißt sind (Anbauteil mit quelle 'Körper n'
    beim Rohr): {Index: Artikel des Rohrs}. Sie werden standardmäßig nicht ins Angebot übernommen (Patrick
    22.10.2026); das Rohr bekommt nur ihre Gravur.
    Kein Anbauteil (12.11.2026, Schrottbehälter-STEP von Patrick): ein Körper an einem Normteil, das nicht
    übernommen wird (Mutter an einer Lasche), und ein Körper, der größer ist als sein „Rohr“ (Volumen) – sonst fiele
    ein echtes Laserteil still weg."""
    index = {(m.get("datei"), str(m.get("koerper"))): i for i, m in enumerate(messwerte)}

    def vol(x):
        try:
            return float(str(x.get("volumen") or "").replace(",", "."))
        except ValueError:
            return None
    out = {}
    for m in messwerte:
        if m.get("_normteil") and m.get("_uebernehmen") is not True:
            continue
        for a in anbau.lesen(m.get("anbauteile")):
            q = str(a.get("quelle") or "")
            if q.startswith("Körper "):
                i = index.get((m.get("datei"), q[len("Körper "):].strip()))
                if i is None or messwerte[i] is m:
                    continue
                va, vr = vol(messwerte[i]), vol(m)
                if va is not None and vr is not None and va > vr:
                    continue
                out.setdefault(i, m.get("artikel") or "")
    return out


def anbau_setzen(m, neu):
    """Ergebnis des Dialogs 'Anbauteile prüfen' in die Messwerte schreiben: Liste, Gravur um den Unterschied.
    Sind danach alle unsicher erkannten Anbauteile entschieden, gilt die Anbauteil-Erkennung als geprüft."""
    alt = anbau.lesen(m.get("anbauteile"))
    for k, v in anbau.anwenden({k: m.get(k) for k in ("gravur", "gravur_anbau", "gravur_konturen")}, alt,
                               neu).items():
        m[k] = str(v)
    m["anbauteile"] = anbau.schreiben(neu) or ""
    if not anbau.offen(neu) and any(anbau.unsicher(a) for a in neu):
        m["sicherheit"] = ";".join(f"{k}=geprüft" if k == "anbauteile" else x for x in
                                   (m.get("sicherheit") or "").split(";") for k in [x.partition("=")[0]])


def art_wechseln(m):
    """Teil auf die andere Art umstellen (Flachstahl ↔ Blech, Profil ↔ Kantteil): die Messwerte der Spalte
    'alternative' gelten, die bisherigen werden die Alternative. Eingaben aus dem Prüfdialog, die zur Art gehören
    (Häkchen, Profil, Werkstoff, Zukaufartikel), fallen weg und werden für die neue Art neu vorbelegt."""
    import json
    alt = alternative(m)
    if alt is None:
        return False
    bisher = {k: m.get(k, "") for k in alt}
    vorher = _art_kennung(m)
    m.update(alt)
    m["alternative"] = json.dumps(bisher, ensure_ascii=False, separators=(",", ":"))
    _eingaben_wechseln(m, vorher, "alternative")
    return True


ART_EINGABEN = ("_uebernehmen", "_profil", "_werkstoff", "_blech_artikel")    # Eingaben des Prüfdialogs je Art


def _art_kennung(m):
    """Art einer Messung für die Ablage der Eingaben: Gruppe und Profilform ('Blech|Blech gekantet')."""
    return f"{art_gruppe(m)}|{m.get('profilform') or ''}"


def _eingaben_wechseln(m, vorher, weg):
    """Nach einem Artwechsel (A-2026-007 B09): die Eingaben der bisherigen Art (Haken, Profil, Werkstoff,
    Blech-Artikel) unter _eingaben_je_art ablegen und die der neuen Art zurückholen, falls sie schon einmal galt (hin
    und zurück verliert nichts); sonst fallen sie weg und werden neu vorbelegt. Der Wechsel kommt in _art_verlauf."""
    import datetime
    ablage = m.setdefault("_eingaben_je_art", {})
    ablage[vorher] = {k: m[k] for k in ART_EINGABEN if k in m}
    for k in ART_EINGABEN:
        m.pop(k, None)
    jetzt = _art_kennung(m)
    if jetzt != vorher:
        m.update(ablage.pop(jetzt, {}))
    m.setdefault("_art_verlauf", []).append(dict(von=vorher, nach=jetzt, weg=weg,
                                                 zeit=datetime.datetime.now().isoformat(timespec="seconds")))


# Zentrale Art-Entscheidung (Patrick 04.11.2026, Messung step_arten): jedes Teil ist in allen drei Gruppen wählbar
ART_BLECH, ART_PROFIL, ART_DREHFRAES = "Blech", "Rohr/Profil", "Dreh-/Frästeil"
ART_GRUPPEN = (ART_BLECH, ART_PROFIL, ART_DREHFRAES)


def art_gruppe(m):
    """Gruppe der Messwerte m: Blech (eben/gekantet), Dreh-/Frästeil oder Rohr/Profil."""
    if not m:
        return None
    if m.get("bauteiltyp") in ("Blech", "Blech gekantet") or m.get("profilform") in ("Blech", "Blech gekantet"):
        return ART_BLECH
    if m.get("bauteiltyp") in DREHFRAES or m.get("profilform") in DREHFRAES:
        return ART_DREHFRAES
    return ART_PROFIL


def _arten_json(m):
    import json
    try:
        d = json.loads(m["arten"]) if m.get("arten") else {}
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


def arten(m):
    """Alle Arten des Teils je Gruppe: {Gruppe: dict(quelle, messung, grund)} – quelle 'aktuell' (m selbst), 'alt'
    (Spalte alternative), 'arten' (Spalte arten) bzw. None mit grund (nicht messbar); messung = Messwerte der Art."""
    out = {}
    out[art_gruppe(m)] = dict(quelle="aktuell", messung=m, grund="")
    alt = alternative(m)
    if alt and art_gruppe(alt) not in out:
        out[art_gruppe(alt)] = dict(quelle="alt", messung=alt, grund="")
    for gr, a in _arten_json(m).items():
        if gr in out or not isinstance(a, dict):
            continue
        if set(a) <= {"grund"}:
            out[gr] = dict(quelle=None, messung=None, grund=a.get("grund") or "nicht messbar")
        else:
            out[gr] = dict(quelle="arten", messung=a, grund="")
    from .zukaufteile import nur_als_zukauf_gemessen
    if nur_als_zukauf_gemessen(m):      # Normteil laut Name: nur als Zukaufteil gemessen (A-2026-007 B04)
        grund = "Normteil laut Bauteilname, nur als Zukaufteil gemessen – nicht als Blech oder Rohr gemessen"
    else:                               # ältere Messungen (vor STEP-JSON 1.28) ohne Spalte arten
        grund = "mit dieser Messung nicht gemessen – STEP neu einlesen"
    for gr in ART_GRUPPEN:
        out.setdefault(gr, dict(quelle=None, messung=None, grund=grund))
    return out


def art_setzen(m, gruppe):
    """Teil auf die Gruppe umstellen (Blech, Rohr/Profil, Dreh-/Frästeil): die Messwerte dieser Art gelten, die
    bisherigen kommen in die Spalte arten (bzw. alternative wie bei art_wechseln). Eingaben aus dem Prüfdialog, die zur
    Art gehören, fallen weg. True, wenn umgestellt."""
    import json
    jetzt = art_gruppe(m)
    if gruppe == jetzt:
        return False
    alt = alternative(m)
    if alt and art_gruppe(alt) == gruppe:
        neu_gesetzt = art_wechseln(m)
    else:
        pool = _arten_json(m)
        neu = pool.get(gruppe)
        if not isinstance(neu, dict) or set(neu) <= {"grund"}:
            return False
        bisher = {k: m.get(k, "") for k in neu}
        vorher = _art_kennung(m)
        m.update(neu)
        pool.pop(gruppe, None)
        pool[jetzt] = bisher
        m["arten"] = json.dumps(pool, ensure_ascii=False, separators=(",", ":"))
        _eingaben_wechseln(m, vorher, "gruppe")
        neu_gesetzt = True
    if neu_gesetzt:
        m.setdefault("_art_gemessen", jetzt)
        if m["_art_gemessen"] == gruppe:
            m.pop("_art_gemessen")
    return neu_gesetzt


# Art ohne Messung (A-2026-007 P1c, Konzept 3.2, Befunde B04/B10): Weg dorthin
WEG_NACHMESSEN, WEG_NAEHERUNG = "nachmessen", "Näherung"
NAEHERUNG_TEXT = "nicht erkannt, Maße aus dem Hüllquader"       # wie step_drehfraes.NAEHERUNG


def art_weg(m, gruppe):
    """Wie wird das Teil zur Art gruppe, wenn es dafür keine Messung gibt? WEG_NACHMESSEN: der Körper wird aus der
    STEP-Datei neu gemessen (Normteil laut Name, nur als Zukaufteil gemessen, oder alte Messung ohne Pool; Datei
    bekannt); WEG_NAEHERUNG: Dreh-/Frästeil mit den Maßen des Hüllquaders (gelb „Näherung“, nur mit Haken übernehmbar);
    None: so nicht möglich (oder schon gemessen)."""
    if gruppe == art_gruppe(m) or (arten(m).get(gruppe) or {}).get("messung") is not None or m.get("fehler"):
        return None
    from .zukaufteile import nur_als_zukauf_gemessen
    if (nur_als_zukauf_gemessen(m) or not m.get("arten")) and m.get("_pfad") and not m.get("_nachgemessen"):
        return WEG_NACHMESSEN
    if gruppe == ART_DREHFRAES and len(_huelle_masse(m)) == 3:
        return WEG_NAEHERUNG
    return None


def _huelle_masse(m):
    try:
        return sorted((float(x) for x in str(m.get("huelle") or "").split("|") if x.strip()), reverse=True)
    except ValueError:
        return []


def _huelle_zahl(x):
    try:
        return float(x) or None
    except (TypeError, ValueError):
        return None


def art_naeherung(m):
    """Dreh-/Frästeil als Näherung aus dem Hüllquader in den Pool der Arten (Spalte arten) legen, damit art_setzen
    umstellen kann (B10: „als Dreh-/Frästeil nicht messbar“ war nicht wählbar). Länge = größtes Hüllmaß, Breite und
    Höhe die beiden anderen; Merkmal NAEHERUNG_TEXT (Zustand „Näherung“, gelb). True, wenn angelegt."""
    import json
    h = _huelle_masse(m)
    if len(h) != 3 or min(h) <= 0:
        return False
    l_, b_, h_ = h
    d = dict(art="Frästeil", laenge=l_, breite=b_, hoehe=h_, merkmale=[NAEHERUNG_TEXT], zusatz=[], nur_abmessung=True,
             volumen=_huelle_zahl(m.get("volumen")), text=f"Frästeil ({NAEHERUNG_TEXT})")
    pool = _arten_json(m)
    pool[ART_DREHFRAES] = dict(bauteiltyp="Frästeil", profilform="Frästeil", abm_a=f"{b_:g}", abm_b=f"{h_:g}",
                               laenge=f"{l_:g}", wandstaerke="0", innen="0", schneidweg="0",
                               sicherheit="profil=unsicher;laenge=sicher;konturen=nicht ausgewertet",
                               pruefstatus="prüfen", art_grund="von Hand gewählt: Näherung aus dem Hüllquader",
                               art_regel="Näherung", drehfraes=json.dumps(d, ensure_ascii=False))
    m["arten"] = json.dumps(pool, ensure_ascii=False, separators=(",", ":"))
    return True


def nachgemessen_einsetzen(m, n):
    """Messwerte n der Nachmessung eines Körpers (STEP-Import.exe --koerper) an die Stelle von m: was der Prüfdialog
    gesetzt hat (Schlüssel mit _ außer dem Netz), Datei, Körper, Artikel, Bauteilname und Lage im Strukturbaum bleiben.
    Ergebnis: das neue dict (Kennzeichen _nachgemessen)."""
    neu = dict(n)
    for k, v in m.items():
        if k.startswith("_") and k != "_netz":
            neu[k] = v
    if not n.get("_netz") and m.get("_netz"):
        neu["_netz"] = m["_netz"]
    for k in ("datei", "koerper", "artikel", "bauteil", "pfad", "knoten", "struktur"):
        if m.get(k) not in (None, ""):
            neu[k] = m[k]
    neu["_nachgemessen"] = True
    return neu


def art_zuruecknehmen(m):
    """Letzten Artwechsel des Teils zurücknehmen (A-2026-007 P1b): wieder die vorige Art mit ihren Eingaben. True,
    wenn zurückgenommen."""
    verlauf = list(m.get("_art_verlauf") or ())
    if not verlauf:
        return False
    letzt = verlauf[-1]
    if letzt.get("weg") == "alternative":
        ok = art_wechseln(m)
    else:
        ok = art_setzen(m, str(letzt.get("von") or "").split("|")[0])
    if ok:
        m["_art_verlauf"] = verlauf[:-1]
    return ok


def art_automatisch(m):
    """Automatisch erkannte Art wiederherstellen (die gemessene Gruppe, _art_gemessen); True, wenn umgestellt."""
    gemessen = m.get("_art_gemessen")
    if not gemessen or gemessen == art_gruppe(m) or not art_setzen(m, gemessen):
        return False
    for k in ("_art_gelernt", "_art_gelernt_am", "_art_gelernt_quelle", "_art_gelernt_gruppe"):
        m.pop(k, None)
    return True


# Zustand der Klassifizierung (A-2026-007 P1d) – als Wort, nie als Prozent (B13)
KL_AUTOMATISCH, KL_GELERNT, KL_HAND = "automatisch erkannt", "wie gelernt", "von Hand"
KL_NAEHERUNG, KL_NORMNAME, KL_PRUEFEN = "Näherung (Maße aus dem Hüllquader)", "Normteil laut Name", "prüfen"
KL_MEHRDEUTIG = "mehrdeutig"        # A-2026-007 P3: Unterart passt zu zwei Klassen (Flansch, Ring)


def _naeherung(m):
    """Maße nur aus dem Hüllquader (Dreh-/Frästeil nicht erkannt, Messprogramm: NAEHERUNG bzw. 'von Hand gewählt')."""
    import json
    d = m.get("drehfraes")
    if isinstance(d, str):
        try:
            d = json.loads(d) if d else {}
        except ValueError:
            d = {}
    merk = (d or {}).get("merkmale") or () if isinstance(d, dict) else ()
    return any("Hüllquader" in str(x) or str(x) == "von Hand gewählt" for x in merk)


def unterart(m):
    """Unterart der Messung für die Anzeige „Klasse – Unterart“, z. B. 'Vierkantrohr', 'Kantteil', 'Stufenwelle',
    'Fräsblock' (Dreh-/Fräs-/Kantteile seit A-2026-007 P3: unterarten.py)."""
    from . import unterarten
    return unterarten.unterart(m)


def klassifizierung(m):
    """Klassifizierung des Teils für das Fenster „Klassifizierung …“ und die Hinweise (A-2026-007 P1d): dict(klasse,
    unterart, zustand (KL_…), quelle, grund, gemessen (automatisch erkannte Klasse), kandidaten (je Klasse: klasse,
    unterart, messbar, aktuell, grund, text), verlauf (Artwechsel: von, nach, weg, zeit)). Die Messwerte bleiben
    unverändert; nur Lesen."""
    from . import unterarten
    from .zukaufteile import nur_als_zukauf_gemessen
    klasse = art_gruppe(m)
    gemessen = m.get("_art_gemessen") or klasse
    if nur_als_zukauf_gemessen(m):
        zustand = KL_NORMNAME
    elif _naeherung(m):     # auch von Hand gewählt (A-2026-007 P1c): die Maße bleiben eine Näherung
        zustand = KL_NAEHERUNG
    elif gemessen != klasse:
        zustand = KL_GELERNT if m.get("_art_gelernt") else KL_HAND
    elif m.get("pruefstatus") == "prüfen" or m.get("ersatz") == "1":
        zustand = KL_PRUEFEN
    elif unterart(m) in unterarten.MEHRDEUTIG:
        zustand = KL_MEHRDEUTIG
    else:
        zustand = KL_AUTOMATISCH
    quelle = {KL_HAND: "Hand", KL_GELERNT: "gelernt", KL_NORMNAME: "Bauteilname"}.get(zustand, "Messung")
    if zustand == KL_NAEHERUNG and gemessen != klasse:
        quelle = "gelernt" if m.get("_art_gelernt") else "Hand"
    kandidaten = []
    for gr, a in arten(m).items():
        mess = a.get("messung")
        kandidaten.append(dict(klasse=gr, unterart=unterart(mess) if mess else "", messbar=mess is not None,
                               aktuell=a.get("quelle") == "aktuell", grund=a.get("grund") or "",
                               text=art_text(mess) if mess else "", weg=None if mess else art_weg(m, gr)))
    kandidaten.sort(key=lambda k: ART_GRUPPEN.index(k["klasse"]) if k["klasse"] in ART_GRUPPEN else 9)
    return dict(klasse=klasse, unterart=unterart(m), zustand=zustand, quelle=quelle, grund=art_grund(m),
                gemessen=gemessen, kandidaten=kandidaten, verlauf=list(m.get("_art_verlauf") or ()),
                katalog=m.get("_katalog") or None)


def klasse_text(m):
    """„Rohr/Profil – Vierkantrohr (von Hand)“ für Tooltips und Hinweise; ohne Zusatz bei automatisch erkannt."""
    k = klassifizierung(m)
    zusatz = "" if k["zustand"] == KL_AUTOMATISCH else f" ({k['zustand']})"
    return f"{k['klasse']} – {k['unterart']}{zusatz}" if k["unterart"] else f"{k['klasse']}{zusatz}"


def art_grund(m):
    """Grund der Art für die Hinweisspalte: gemerkt bzw. von Hand umgestellt, sonst der Grund der Regelliste (leer =
    wie gemessen)."""
    if m.get("_art_gelernt") and m.get("_art_gemessen") and m["_art_gemessen"] != art_gruppe(m):
        return art_gelernt_text(m)
    if m.get("_art_gemessen") and m["_art_gemessen"] != art_gruppe(m):
        return f"Art von Hand: {art_gruppe(m)} statt {m['_art_gemessen']}"
    return m.get("art_grund") or ""


ART_GELERNT = "step_art_gelernt"    # Einstellung: {art_schluessel: Gruppe} (Patrick 04.11.2026, für alle Kunden)
ART_GELERNT_MAX = 5000


def art_schluessel(m):
    """Kennung der Geometrie unabhängig von der Art (Hüllmaße, Volumen, Flächen- und Kantenzahl) – gleiches Teil beim
    nächsten Import gleiche Art; '' ohne Messwerte."""
    masse = sorted(round(float(v) * 2) / 2 for v in str(m.get("huelle") or "").split("|") if v.strip())
    if len(masse) != 3 or not _z(m, "volumen"):
        return ""
    return "|".join([f"{x:g}" for x in masse] + [f"{_z(m, 'volumen') / 10:.0f}", str(m.get("n_flaechen") or ""),
                                                 str(m.get("n_kanten") or "")])


def lern_kennung(m):
    """Schlüssel fürs Lernen (A-2026-007 P4, B07): der Fingerabdruck v2 der Messung (Spalte kennung, ab STEP-Messung
    1.32: Trägheitsradien, Volumen, Oberfläche, Flächen, Kanten, Händigkeit; lage- und drehunabhängig, unterscheidet
    Bohrungslage und Spiegelteile), sonst der alte art_schluessel."""
    k = str(m.get("kennung") or "")
    return k if k.startswith("2|") else art_schluessel(m)


def _gelernt_suchen(gelernt, m):
    """Eintrag zu einem Teil: erst mit dem Fingerabdruck v2, dann (Altbestand) mit dem alten Schlüssel."""
    for s in dict.fromkeys((lern_kennung(m), art_schluessel(m))):
        if s and s in (gelernt or {}):
            return gelernt[s]
    return None


def _gelernt_wert(v):
    """Eintrag der Einstellung ART_GELERNT: (Gruppe, Datum 'TT.MM.JJJJ' oder ''); ältere Einträge nur die Gruppe."""
    if isinstance(v, (list, tuple)) and v:
        return str(v[0]), str(v[1]) if len(v) > 1 and v[1] else ""
    return (str(v), "") if v else ("", "")


def art_gelernt_text(m):
    """Grund für die Hinweisspalte bei gemerkter Art (L3), z. B. 'Art wie am 07.11.2026 von Hand gewählt: Rohr/Profil
    (erkannt Dreh-/Frästeil)'."""
    am = m.get("_art_gelernt_am")
    text = f"Art wie am {am} von Hand gewählt" if am else "Art wie beim letzten Mal von Hand gewählt"
    if m.get("_art_gelernt_quelle"):        # A-2026-007 P4: je Kunde, freigegeben oder Altbestand
        text += f" ({m['_art_gelernt_quelle']})"
    if m.get("_art_gemessen") and m["_art_gemessen"] != art_gruppe(m):
        text += f": {art_gruppe(m)} (erkannt {m['_art_gemessen']})"
    return text


def arten_gelernt_anwenden(messwerte, gelernt):
    """Gemerkte Arten (Einstellung ART_GELERNT) auf die Messwerte anwenden; Zahl der umgestellten Teile. Seit L3
    (08.11.2026) bleibt das Teil grün (nur der Hinweis nennt die gemerkte Wahl), sofern sonst nichts zu prüfen ist."""
    n = 0
    for m in messwerte:
        v = _gelernt_suchen(gelernt, m)
        gr, am = _gelernt_wert(v)
        if gr and gr != art_gruppe(m) and art_setzen(m, gr):
            m["_art_gelernt"] = True
            m["_art_gelernt_gruppe"] = gr
            if am:
                m["_art_gelernt_am"] = am
            if isinstance(v, (list, tuple)) and len(v) > 2 and v[2]:
                m["_art_gelernt_quelle"] = str(v[2])
            n += 1
    return n


def arten_gelernt_zuruecknehmen(messwerte):
    """Anderer Kunde im Prüfdialog (Lernen je Kunde, A-2026-007 P4): automatisch gelernte Arten zurücknehmen, damit die
    Regeln des neuen Kunden gelten. Nur Teile, die noch auf der gelernten Art stehen; von Hand Umgestelltes bleibt.
    Zahl der zurückgenommenen Teile."""
    n = 0
    for m in messwerte:
        gr = m.get("_art_gelernt_gruppe")
        if m.get("_art_gelernt") and gr and gr == art_gruppe(m) and art_automatisch(m):
            m.pop("_art_gelernt_gruppe", None)
            n += 1
    return n


def arten_gelernt_merken(gelernt, neu, heute=None):
    """Neue Wahl {art_schluessel: Gruppe} zu den gemerkten Arten (die neuesten zuletzt, höchstens ART_GELERNT_MAX);
    gemerkt wird [Gruppe, Datum] (L3: Datum im Hinweis beim nächsten Import)."""
    import datetime
    tag = (heute or datetime.date.today()).strftime("%d.%m.%Y")
    out = dict(gelernt or {})
    for k, v in (neu or {}).items():
        out.pop(k, None)
        out[k] = [_gelernt_wert(v)[0], tag]
    return dict(list(out.items())[-ART_GELERNT_MAX:])


PROFIL_GELERNT = "step_profil_gelernt"     # Einstellung {Kundennr: {gemessenes Profil: gewähltes Profil}} (C3)
PROFIL_GELERNT_MAX = 500                   # je Kunde


def _profil_lernbar(m):
    return _rohrteil(m) and art_gruppe(m) == ART_PROFIL and not m.get("_knickrahmen")


def profile_gelernt_anwenden(messwerte, regeln, profile):
    """Regeln des Kunden aus seinen Korrekturen (Optimierungsplan C3, Patrick 05.11.2026: automatisch anwenden): hat
    er beim letzten Import statt des gemessenen Profils ein anderes gewählt, bekommt jedes Teil mit diesem gemessenen
    Profil gleich das gewählte (andere Form: Profilform wie im Prüfdialog umgestellt, Messwerte und Konturen bleiben).
    Das Teil steht in der Ampel gelb mit „Regel des Kunden“. regeln = {gemessen: gewählt} dieses Kunden; je Teil
    merkt _profil_gemessen das gemessene Profil (Schlüssel fürs Lernen). Ergebnis: Zahl der umgestellten Teile."""
    n = 0
    for m in messwerte:
        if not _profil_lernbar(m):
            continue
        m.setdefault("_profil_gemessen", profil_vorschlag(m, profile) or "")
        ziel = (regeln or {}).get(m["_profil_gemessen"])
        if not ziel or ziel == m["_profil_gemessen"] or ziel not in profile \
                or m.get("_profil") not in (None, "", m["_profil_gemessen"]):      # von Hand gewählt: bleibt
            continue
        form = (profile[ziel] or {}).get("form")
        if form and form != m.get("profilform"):
            m.setdefault("_form_gemessen", m.get("profilform"))
            m["profilform"] = form
        m["_profil"] = ziel
        m["_profil_regel"], m["_profil_regel_ziel"] = m["_profil_gemessen"], ziel
        n += 1
    return n


def profile_gelernt_zuruecknehmen(messwerte):
    """Angewendete Regeln zurücknehmen (anderer Kunde im Prüfdialog): gemessenes Profil und Profilform wieder."""
    for m in messwerte:
        if m.pop("_profil_regel", None) is None:
            continue
        m.pop("_profil_regel_ziel", None)
        m["_profil"] = m.get("_profil_gemessen") or ""
        if m.get("_form_gemessen"):
            m["profilform"] = m.pop("_form_gemessen")


def profil_regel_verlassen(m, profil, profile):
    """Prüfdialog: statt des Profils der Regel des Kunden ist ein anderes gewählt (zurückgestellt oder von Hand). Die
    Regel gilt für das Teil nicht mehr; hatte sie die Profilform umgestellt und hat das gewählte Profil die gemessene
    Form (bzw. ist es das gemessene), gilt wieder die gemessene Form, damit Profil und Enden wie im STEP bleiben
    (Fehler-Durchgang 05.11.2026). Ergebnis: True, wenn die Regel verlassen wurde."""
    ziel = m.get("_profil_regel_ziel")
    if not m.get("_profil_regel") or not ziel or profil == ziel:
        return False
    form = m.get("_form_gemessen")
    if form and (profil == m["_profil_regel"] or (profile.get(profil) or {}).get("form") == form):
        m["profilform"] = m.pop("_form_gemessen")
    m.pop("_profil_regel")
    m.pop("_profil_regel_ziel")
    return True


def profile_gelernt_merken(regeln, messwerte, profile):
    """Korrekturen des Prüfdialogs als Regeln des Kunden: übernommenes Teil mit anderem Profil als gemessen → Regel
    gemessen → gewählt; wieder das gemessene gewählt → Regel weg. Ergebnis: neue Regeln (neueste zuletzt)."""
    out = dict(regeln or {})
    for m in messwerte:
        gemessen = m.get("_profil_gemessen")
        if not gemessen or not _profil_lernbar(m) or m.get("_uebernehmen") is False:
            continue
        gewaehlt = (m.get("_profil") or profil_vorschlag(m, profile) or "").strip()   # leer = Vorschlag
        if not gewaehlt:
            continue
        out.pop(gemessen, None)
        if gewaehlt != gemessen:
            out[gemessen] = gewaehlt
    return dict(list(out.items())[-PROFIL_GELERNT_MAX:])


def gleiches_profil(m, profil, tol=0.1):
    """Hat das Profil der Position dieselbe Form und dieselben Außenmaße wie gemessen (Breite/Höhe in beliebiger
    Reihenfolge, ± tol mm)?"""
    if not profil or profil.get("form") != m.get("profilform"):
        return False
    if profil.get("form") == "Flachstahl":      # Breite × Dicke (das Profil führt die Dicke als Wand)
        return abs(_z(m, "abm_a") - float(profil.get("a") or 0)) <= tol and \
            abs(_wand(m) - float(profil.get("wand") or 0)) <= tol
    if profil.get("form") == vieleckprofile.FORM:     # Schlüsselweite und Seitenzahl (Q2)
        v = vieleckprofile.aus_messung(m)
        return bool(v) and abs(v[0] - float(profil.get("a") or 0)) <= tol and \
            vieleckprofile.seitenzahl(profil.get("b")) == vieleckprofile.seitenzahl(v[1])
    a, b = _z(m, "abm_a"), _z(m, "abm_b") or _z(m, "abm_a")
    pa = float(profil.get("a") or 0)
    pb = float(profil.get("b") or 0) or pa
    return min(abs(a - pa) + abs(b - pb), abs(a - pb) + abs(b - pa)) <= 2 * tol


def rohr_geschlossen(m):
    """True, wenn die Messwerte das offen gezeichnete Rohr als Rohr sind (step_offenes_rohr): Spalt geschlossen bzw.
    aus dem Rohr mit je einem Steg an den Enden."""
    s = m.get("sicherheit") or ""
    return "offene_seite=ergänzt" in s or "offene_seite=stege" in s


def _stege(m):
    """True, wenn das Rohr die offene Seite bis auf Stege an den Enden ausgeschnitten hat (sonst Spalt geschlossen)."""
    return "offene_seite=stege" in (m.get("sicherheit") or "")


def schalen(m):
    """Halbschale, von der mehrere aus einem Rohrumfang passen (offene_seite je_umfang > 1, step_offenes_rohr._schalen):
    dict(je_umfang, schale_grad, luft, schale_schnitt) oder None."""
    if not rohr_geschlossen(m) or not _stege(m):
        return None
    try:
        os_ = json.loads(m.get("offene_seite") or "null") or {}
    except ValueError:
        return None
    return os_ if int(os_.get("je_umfang") or 1) > 1 and os_.get("schale_schnitt") else None


def schalen_gewaehlt(m):
    """Mehrere Schalen je Umfang gewählt (Vorgabe ja, wenn sie passen; im Prüfdialog umschaltbar)."""
    return bool(schalen(m)) and m.get("_schalen", True) is not False


def geschlossen(m):
    """Offen gezeichnetes Rohr: die Messwerte der anderen Fassung (Spalte 'geschlossen', JSON {Spalte: Wert}) –
    beim offenen Teil das Rohr mit ergänzter Wand, beim geschlossenen das offene Teil – oder None."""
    try:
        return json.loads(m["geschlossen"]) if m.get("geschlossen") else None
    except ValueError:
        return None


def rohr_wechseln(m):
    """Offen gezeichnetes Rohr ↔ Rohr mit ergänzter Wand (Patrick 25.10.2026): die Messwerte der Spalte
    'geschlossen' gelten, die bisherigen kommen dorthin. Die Spalte 'alternative' (andere Art des offenen Teils,
    z. B. Kantteil) bleibt beim offenen Teil. Eingaben aus dem Prüfdialog, die zur Art gehören, fallen weg."""
    zu = geschlossen(m)
    if zu is None:
        return False
    zu = {k: v for k, v in zu.items() if k not in ("alternative", "geschlossen")}
    bisher = {k: m.get(k, "") for k in zu}
    m.update(zu)
    m["geschlossen"] = json.dumps(bisher, ensure_ascii=False, separators=(",", ":"))
    for k in ("_uebernehmen", "_profil", "_werkstoff", "_blech_artikel"):
        m.pop(k, None)
    _ergaenzte_wand_zeigen(m)
    return True


def _ergaenzte_wand_zeigen(m):
    """3D-Netz eines offen gezeichneten Rohrs: Stege bzw. geschlossener Spalt rot (Art EW), wenn das Teil als Rohr
    gilt, sonst blassrot (Art EO, wird nicht gefertigt); was über den Rohrquerschnitt ragt, orange (UW, fällt weg)
    bzw. grau (UO, Teil bleibt offen)."""
    if not m.get("_netz"):
        return
    import zlib
    try:
        n = json.loads(zlib.decompress(m["_netz"]).decode("utf-8"))
    except (zlib.error, ValueError):
        return
    t = n.get("t") or {}
    neu = False
    for von, nach in ((("EO", "EW"), ("UO", "UW")) if rohr_geschlossen(m) else (("EW", "EO"), ("UW", "UO"))):
        if von in t:
            t[nach] = t.pop(von)
            neu = True
    if neu:
        m["_netz"] = zlib.compress(json.dumps(n, separators=(",", ":")).encode("utf-8"), 6)


C_SCHLITZ_ROHR = 20.0    # mm, wie step_geometrie.C_SCHLITZ_ROHR


def kant_grund(m):
    """Grund der Art bei Kantteilen für die Hinweisspalte (Patrick 03.11.2026: keine Missverständnisse) oder ''."""
    from . import normprofile
    n = str(m.get("normprofil") or "")
    if m.get("profilform") in ("L-Profil", "U-Profil", "C-Profil") and n.startswith(normprofile.KANT_REIHEN):
        return f"Standard-Kantprofil {n}: Profil für den Rohrlaser"
    if m.get("profilform") == "C-Profil" and n.startswith(normprofile.HALFEN_NAME):
        return f"{n} (Ankerschiene): Profil für den Rohrlaser, kein Rechteckrohr"
    if m.get("profilform") == "L-Profil" and (alternative(m) or {}).get("profilform") == "Blech gekantet":
        if ((blech(alternative(m)) or {}).get("abwicklung") or {}).get("scharf"):
            return "Winkel scharfkantig: L-Profil (Kantteil als Auswahl in der Spalte Art)"
        return "Winkel mit Biegeradius, von Hand als L-Profil (Kantteil als Auswahl in der Spalte Art)"
    if m.get("profilform") != "Blech gekantet":
        return ""
    alt = alternative(m) or {}
    if alt.get("profilform") == "L-Profil":     # Winkel (Patrick 03.11.2026)
        scharf = ((blech(m) or {}).get("abwicklung") or {}).get("scharf")
        return ("Winkel scharfkantig, von Hand als Kantteil (L-Profil als Auswahl)" if scharf else
                "Winkel mit Biegeradius (außen = innen + Dicke): immer Kantteil (L-Profil als Auswahl)")
    if geschlossen(m):
        return "Blech gekantet (Rohr als Auswahl in der Spalte Art)"
    if alt.get("profilform") in ("L-Profil", "U-Profil", "C-Profil"):
        return f"Blech gekantet: kein Standard-Kantprofil ({alt['profilform']} als Auswahl)"
    if alt.get("profilform"):
        return f"Blech gekantet: {alt['profilform']} als Auswahl"
    return ""


def fasen_vorbelegen(messwerte, profile):
    """Flachstahl mit Längsfasen (Schneidkante, angefaste Leiste): die Messung nennt das Profil unsicher, weil der
    Querschnitt kein Rechteck ist. Steht ein Flachstahl mit diesen Maßen in den Stammdaten, ist das Profil klar –
    das Teil wird ohne Anhaken übernommen (Querschnitt wie in der STEP, der Hinweis bleibt; Patrick 10.11.2026, E4).
    Ohne passenden Flachstahl (z. B. Holzleiste 65 × 19 in einer Baugruppe) bleibt es beim Bestätigen.
    Ergebnis: Anzahl so erkannter Teile."""
    n = 0
    for m in messwerte:
        if m.get("profilform") == "Flachstahl" and "Längsfasen" in str(m.get("hinweise") or "") \
                and "_fase_bekannt" not in m:
            m["_fase_bekannt"] = finde_profil(m, profile) is not None
            n += bool(m["_fase_bekannt"])
    return n


def offene_rohre_vorbelegen(messwerte, profile, maschine=None):
    """Offen gezeichnete Quadrat-/Rechteck-/Rundrohre (U offen, C mit Schlitz, Kantteil mit Lasche, Halbschale;
    Patrick 25.10.2026): immer als Rohr aus dem nächstgrößeren Normrohr (Messung; Freigabe „c: immer Rohr, Kantteil
    von Hand“, auch wenn ein U/C der Stammdaten passt). Steht das Rohr nicht in den Stammdaten, gilt die Profil-ID der
    Messung (beim Rechnen wird das Profil aus der ID angelegt). Ausnahme: das Rohr geht nicht auf die Maschine
    (max. Hüllkreis-Ø bzw. Metergewicht, Patrick: „darüber hinaus immer Kantteil“) oder kein Normrohr passt
    (Sondermaß, außer es steht so in den Stammdaten) – dann bleibt das Teil offen, als
    Kantteil, wenn es die Messung als Alternative hat. Im Prüfdialog umschaltbar. Nur einmal je Teil (_rohr_vorbelegt).
    Ergebnis: Anzahl umgestellter Teile."""
    from .rechnen import grenze_ueberschritten
    n = 0
    for m in messwerte:
        zu = geschlossen(m)
        if m.get("_rohr_vorbelegt") or zu is None or rohr_geschlossen(m):
            continue
        m["_rohr_vorbelegt"] = True
        if m.get("profilform") == "Blech gekantet":     # Kantteil (Messung, rohr_grund): das Rohr nur als Auswahl
            continue
        pid = finde_profil(zu, profile) or zu.get("profil_id_vorschlag")
        if not pid:
            continue
        pr = profile.get(pid) or dict(form=zu.get("profilform"), a=profil_masse(zu)[0], b=profil_masse(zu)[1] or None)
        kgm = _z(zu, "flaeche") * 7.85 / 1000 or None          # Stahl; die Grenze ist ein Richtwert
        grund = grenze_ueberschritten(maschine, pr, kgm) if maschine else None
        try:
            os_ = json.loads(zu.get("offene_seite") or "null") or {}
        except ValueError:
            os_ = {}
        if not grund and os_.get("normrohr") is False and not finde_profil(zu, profile):
            grund = "kein Rohrmaß (Sondermaß)"     # Patrick: „wenn die Maße keine Rohrmaße sind, automatisch Kantteil“
        if not grund and m.get("profilform") == "C-Profil" and _z(os_, "breite") > C_SCHLITZ_ROHR + 1e-6 \
                and not finde_profil(zu, profile):
            grund = f"C mit Lippen, Schlitz über {C_SCHLITZ_ROHR:g} mm"     # Patrick 03.11.2026
        if not grund and _z(os_, "vergroessert") > 0 and not finde_profil(zu, profile):
            grund = "Rohr wäre größer als das Teil"     # Patrick 03.11.2026: nur mit den Außenmaßen des Teils
        if not grund and os_.get("ueberstand"):     # liegt in keinem Rohr ganz (Patrick: „es soll nichts wegfallen“)
            grund = "Teil liegt nicht ganz im Rohr"
        if grund:
            text = f"Offenes Rohr: {pid} – {grund}, bleibt " + (
                "Kantteil" if (alternative(m) or {}).get("profilform") == "Blech gekantet"
                and not finde_profil(m, profile) else "offen")
            if m.get("profilform") != "Blech gekantet" and (alternative(m) or {}).get("profilform") == "Blech gekantet" \
                    and not finde_profil(m, profile):
                # L/U/C, das so in den Stammdaten steht, bleibt Profil (wie kantteile_vorbelegen; U mit Ausklinkung am
                # Flanschende wurde sonst Kantteil, ohne Ausklinkung nicht, Patrick 31.10.2026)
                art_wechseln(m)
            m["hinweise"] = "; ".join(filter(None, [m.get("hinweise"), text]))
            continue
        n += rohr_wechseln(m)
    return n


def kantteile_vorbelegen(messwerte, profile):
    """Grenzfall Profil/Kantteil (scharfkantig gezeichnetes L-, U- oder C-Profil, Patrick 23.10.2026): Profil, wenn
    ein passendes Profil in den Stammdaten steht, sonst Kantteil (Blech gekantet mit Abwicklung). Nur einmal je Teil
    (_art_vorbelegt), damit eine Wahl im Prüfdialog bleibt. Ergebnis: Anzahl umgestellter Teile. Ein Winkel bleibt
    L-Profil (Patrick 03.11.2026), der Kantteil steht in der Spalte Art zur Wahl."""
    n = 0
    for m in messwerte:
        if m.get("_art_vorbelegt"):
            continue
        m["_art_vorbelegt"] = True
        alt = alternative(m)
        # Winkel (Patrick 03.11.2026): scharfkantig bzw. außen scharf, innen Radius ist immer ein L-Profil
        if (m.get("profilform") in ("U-Profil", "C-Profil") and alt
                and alt.get("profilform") == "Blech gekantet" and not finde_profil(m, profile)):
            n += art_wechseln(m)
    return n


VON_HAND = "von Hand nachgetragen"


def von_hand(m, form, profil_id, profile):
    """Nicht erkanntes Teil von Hand als Rohr/Profil nachtragen (Patrick 22.10.2026): Profilform und Profil-ID aus dem
    Prüfdialog, Maße aus den Stammdaten bzw. der Profil-ID ('QR 40x40x3'), sonst aus dem Hüllmaß; Länge = größtes
    Hüllmaß, zwei gerade Enden; Konturen der Messung bleiben, wenn ihre Länge zum Hüllmaß passt (sonst im
    Schneidweg-Rechner ergänzen). Prüfstatus 'prüfen', angehakt.
    Die Messung bleibt unter '_original' (zurück mit von_hand_zuruecknehmen). False, wenn kein Hüllmaß bekannt ist."""
    from .optimierung import profil_aus_name, schnittlaenge
    try:
        h = sorted((float(x) for x in (m.get("huelle") or "").split("|") if x), reverse=True)
    except ValueError:
        h = []
    if len(h) != 3 or h[0] <= 0 or not form:
        return False
    original = m.get("_original") or {k: v for k, v in m.items() if not k.startswith("_")}
    pr = profile.get(profil_id) or (profil_aus_name(profil_id) if profil_id else None) or {}
    a = float(pr.get("a") or h[1])
    b = float(pr.get("b") or (h[2] if form in MIT_B else 0) or 0)
    wand = float(pr.get("wand") or 0)
    ende = schnittlaenge(form, a, b, wand, pr.get("flaeche_manuell"), wand_flansch=pr.get("wand_max")) or 2 * (a + b)
    netz = m.get("_netz")
    # Konturen der Messung übernehmen (Patrick 23.10.2026), wenn sie längs zum Hüllmaß passen (Länge gemessen)
    try:
        liste = json.loads(original.get("konturen_liste") or "[]")
    except (TypeError, ValueError):
        liste = []
    konturen = [d for d in liste if isinstance(d, dict) and d.get("art") not in ("Ende A", "Ende B")
                and d.get("z") is not None] if isinstance(liste, list) else []
    behalten = bool(konturen) and abs(_z(original, "laenge") - h[0]) <= 1.0
    m.clear()
    m.update(original)
    m.update(profilform=form, abm_a=str(a), abm_b=str(b), wandstaerke=str(wand), laenge=str(h[0]),
             ende_a=str(ende), ende_b=str(ende), ende_a_gerade="1", ende_b_gerade="1", schneidweg=str(2 * ende),
             konturen="2", innen="0", innen_konturen="0", gravur="0", gravur_konturen="0", bohrungen="",
             innen_liste="", konturen_liste="", profil_id_vorschlag=profil_id or "", pruefstatus="prüfen",
             sicherheit="profil=von Hand", alternative="", anbauteile="", trennung="", bauteiltyp="Profil",
             hinweise=f"{VON_HAND} ({original.get('hinweise') or 'nicht messbar'}): Länge aus Hüllmaß, gerade "
                      "Enden, Konturen im Schneidweg-Rechner ergänzen")
    if behalten:
        innen = _z(original, "innen")
        m.update(konturen_liste=json.dumps(konturen, ensure_ascii=False), innen=str(innen),
                 innen_konturen=original.get("innen_konturen") or "0", gravur=original.get("gravur") or "0",
                 gravur_konturen=original.get("gravur_konturen") or "0", bohrungen=original.get("bohrungen") or "",
                 innen_liste=original.get("innen_liste") or "", schneidweg=str(2 * ende + innen),
                 konturen=str(2 + int(_z(original, "innen_konturen"))),
                 hinweise=m["hinweise"].replace("Konturen im Schneidweg-Rechner ergänzen",
                                                f"{len(konturen)} Konturen aus der Messung übernommen, im "
                                                "Schneidweg-Rechner prüfen"))
    m["_original"], m["_uebernehmen"], m["_profil"] = original, True, profil_id or None
    if netz:        # Rohnetz der Messung (Art N = nicht übernehmbar) jetzt als Außenwand
        import zlib
        try:
            n = json.loads(zlib.decompress(netz).decode("utf-8"))
            if "N" in (n.get("t") or {}):
                n["t"]["A"] = n["t"].pop("N")
                if "N" in (n.get("tf") or {}):        # Flächenkatalog je Dreieck mit umbenennen
                    n["tf"]["A"] = n["tf"].pop("N")
                netz = zlib.compress(json.dumps(n, separators=(",", ":")).encode("utf-8"), 6)
        except (zlib.error, ValueError):
            pass
        m["_netz"] = netz
    return True


def von_hand_zuruecknehmen(m):
    """Nachtrag zurücknehmen: wieder die Messung (nicht übernehmbar)."""
    original = m.get("_original")
    if not original:
        return False
    netz = m.get("_netz")
    m.clear()
    m.update(original)
    if netz:        # wieder als nicht übernehmbar zeigen
        import zlib
        try:
            n = json.loads(zlib.decompress(netz).decode("utf-8"))
            if "A" in (n.get("t") or {}) and len(n["t"]) == 1:
                n["t"]["N"] = n["t"].pop("A")
                if "A" in (n.get("tf") or {}):
                    n["tf"]["N"] = n["tf"].pop("A")
                netz = zlib.compress(json.dumps(n, separators=(",", ":")).encode("utf-8"), 6)
        except (zlib.error, ValueError):
            pass
        m["_netz"] = netz
    return True


BLECH_GRENZE = 0.1      # mm: so weit darf eine Innenkontur im Blech-Editor neben der STEP liegen (wie step_gegenprobe)


def blech_gegenprobe(b):
    """Gegenprobe Blech (Patrick 03.11.2026: „wirklich jede Kontur“): Hinweistext, wenn eine Innenkontur nicht wie in
    der STEP übernommen ist (Abweichung der Messung über BLECH_GRENZE, Form nicht erkannt, oder weniger Konturen mit
    Lage als gemessen), sonst None. Messungen vor 0.9.237 haben keine Abweichung (nur die Zahl wird verglichen)."""
    kl = [k for k in (b or {}).get("konturen_lage") or () if isinstance(k, dict)]
    n = int(float((b or {}).get("innen") or 0))
    if not kl:
        return None
    weit = max((float(k.get("abweichung") or 0) for k in kl), default=0.0)
    offen = sum(1 for k in kl if k.get("art") == "Kontur")
    teile = []
    if weit > BLECH_GRENZE:
        teile.append(f"Kontur bis {dez(round(weit, 2))} mm neben der STEP")
    if offen:
        teile.append(f"{offen} Kontur{'en' if offen > 1 else ''} ohne erkannte Form (nur Schnittlänge)")
    if n > len(kl):
        teile.append(f"{n - len(kl)} von {n} Innenkonturen ohne Lage")
    return "Blech-Gegenprobe: " + ", ".join(teile) + " – im Blech-Editor prüfen" if teile else None


LESER_HINWEIS = "STEP-Leser meldet"     # wie step_geometrie: Meldung zur Datei allein macht nicht gelb
KANT_HINWEIS = "Abwicklung prüfen"     # Hinweis der Messung bei jedem Kantteil (step_geometrie)
KANT_GEPRUEFT = "Abwicklung mit 3D-Gegenprobe bestätigt"


def kant_gegenprobe(m):
    """3D-Gegenprobe eines Kantteils (Patrick 12.11.2026, „Konturen und Darstellung oft falsch bei komplizierten
    Teilen“): das Teil wie im Blech-Editor aus der Abwicklung gefaltet (blech3d) und mit dem Netz der STEP
    verglichen. Ergebnis (passt, Text) oder None (kein Kantteil mit Abwicklung oder ohne Netz)."""
    if m.get("profilform") != "Blech gekantet" or not m.get("_netz"):
        return None
    from . import schnellimport
    if schnellimport.nur_linien(m["_netz"]):       # Schnellimport ohne Dreiecke: nicht vergleichbar
        return None
    b = blech(m)
    if not b or not isinstance(b.get("abwicklung"), dict):
        return None
    from . import blech as bl, blech3d
    from .netz_daten import entpacken
    try:
        e = bl.aus_step(b, None, 1)
        g = blech3d.gegenprobe(blech3d.netz(e, bl.zuschnitt(e)), entpacken(m["_netz"]))
    except (ValueError, ZeroDivisionError, TypeError, KeyError):
        return None
    if g is None:
        return None
    if blech3d.gegenprobe_passt(g):
        return True, f"3D-Gegenprobe: gefaltet wie in der STEP (Abweichung {dez(round(g[0], 1))} mm)"
    teile = []
    if g[0] > g[1]:
        teile.append(f"bis {dez(round(g[0], 1))} mm anders gefaltet")
    if abs(g[2] - 1) > blech3d.GEGEN_FLAECHE:
        teile.append(f"Oberfläche {dez(round(abs(g[2] - 1) * 100))} % {'kleiner' if g[2] < 1 else 'größer'}")
    return False, "3D-Gegenprobe: im Blech-Editor " + " und ".join(teile) + " als in der STEP – Abwicklung prüfen"


def kantteile_gegenprobe(messwerte):
    """Vor dem Prüfdialog: Kantteile, deren gefaltete Abwicklung zur STEP passt und die sonst nichts zu prüfen haben,
    sind nicht mehr gelb (Prüfstatus plausibel, Hinweis „Abwicklung mit 3D-Gegenprobe bestätigt“); passt sie nicht,
    steht die Abweichung im Hinweis. Nur einmal je Teil (_kant_gegenprobe). Ergebnis: Anzahl bestätigter Teile."""
    n = 0
    for m in messwerte:
        if "_kant_gegenprobe" in m or m.get("profilform") != "Blech gekantet":
            continue
        erg = kant_gegenprobe(m)
        m["_kant_gegenprobe"] = erg
        if erg is None:
            continue
        passt, text = erg
        hinweise = [h.strip() for h in str(m.get("hinweise") or "").split(";") if h.strip()]
        if passt:
            hinweise = [h.replace(KANT_HINWEIS, KANT_GEPRUEFT) if h.startswith("Kantteil (") else h for h in hinweise]
        m["hinweise"] = "; ".join(hinweise + [text])
        rest = [h for h in hinweise if not h.startswith("Kantteil (") and not h.startswith(LESER_HINWEIS)]
        if passt and m.get("pruefstatus") == "prüfen" and not rest and not unsicher(m) and not m.get("fehler"):
            m["pruefstatus"] = "plausibel"
            n += 1
    return n


ROHR_GEPRUEFT = "3D-Gegenprobe: Editor liegt wie die STEP"
FASE_HINWEIS = "Fase erkannt"     # wie step_geometrie: Fase am Ende ist nur ein Hinweis


def rohr_gegenprobe(m, profile, d3=False):
    """3D-Gegenprobe eines Rohrs oder offenen Profils schon vor dem Prüfdialog (Patrick 12.11.2026, „den Rohr-Import
    genauso umbauen“): das Modell des Schneidweg-Rechners aus den Eingaben, die das Übernehmen anlegt, gegen die
    Linien der STEP (step_gegenprobe, wie beim Übernehmen; das Ergebnis wird gemerkt und dort wiederverwendet).
    Ergebnis (passt, Text, Abweichung mm) oder None (nicht vergleichbar)."""
    from . import step_gegenprobe
    form = m.get("profilform")
    if form not in step_gegenprobe.FORMEN + step_gegenprobe.OFFEN or not m.get("_netz") or _z(m, "laenge") <= 0 \
            or m.get("fehler"):
        return None
    pid = m.get("_profil") or finde_profil(m, profile)
    profil = profile.get(pid) if pid else None
    if profil is None:      # nicht in den Stammdaten: Profil wie gemessen (so legt es das Übernehmen an)
        profil = dict(profil_id=m.get("profil_id_vorschlag") or "", form=form, a=round(_z(m, "abm_a"), 2),
                      b=round(_z(m, "abm_b"), 2) if form in MIT_B else None, wand=round(_wand(m), 2))
    if not gleiches_profil(m, profil):
        return None
    try:
        gehr_3d, bohr_3d = kandidaten_3d(m)
        rechner = rechner_eingaben(m, form, profil.get("a") or m.get("abm_a"), profil.get("b") or m.get("abm_b"),
                                   bool(m.get("_d3", d3)) and bool(gehr_3d or bohr_3d or sonder_3d(m)))
        if not rechner:
            return None
        from .schneidweg import konturen_umstellen
        if konturen_umstellen(rechner, dict(profil, profil_id=pid or profil.get("profil_id")))[1]:
            return None     # Konturen werden für das Profil umgestellt: das Übernehmen vergleicht dann nicht
        laenge = round(_z(m, "laenge"), 1)
        rechner = vergleich_wie_step(rechner)
        ab = step_gegenprobe.abweichung(m, profil, rechner, laenge)
        fasen = fase_zonen(m, laenge)
        if ab and fasen and step_gegenprobe.hinweis(*ab) and form in step_gegenprobe.FORMEN:
            # Fase am Ende (wird nicht gelasert, der Editor schneidet gerade): diesen Bereich nicht vergleichen
            ohne_fase = step_gegenprobe.abweichung(m, profil, rechner, laenge, fasen)
            if ohne_fase and not step_gegenprobe.hinweis(*ohne_fase):
                return True, (f"{ROHR_GEPRUEFT} (Abweichung {dez(round(ohne_fase[0], 2))} mm; die Fase am Ende ist "
                              f"nicht verglichen, sie wird nicht gelasert)"), ohne_fase[0]
    except (ValueError, TypeError, KeyError, ZeroDivisionError):
        return None
    if not ab:
        return None
    h = step_gegenprobe.hinweis(*ab)
    if h:
        return False, ("3D-Gegenprobe: " + h + gegenprobe_ursache(m)
                       + ". Rechtsklick „Wie in der STEP übernehmen“ nimmt das Teil ohne Editor-Modell"), ab[0]
    return True, f"{ROHR_GEPRUEFT} (Abweichung {dez(round(ab[0], 2))} mm)", ab[0]


MEHRERE_HINWEIS = "Mehrere Teile in einem Körper"
WIE_STEP_HINWEIS = ("wie in der STEP übernommen: Länge, Schneidweg und Konturen aus der Messung, kein neu aufgebautes "
                    "Editor-Modell")


def wie_step_moeglich(m):
    """Rohr oder Profil, das statt neu aufgebaut auch wie in der STEP übernommen werden kann (Schneidweg und
    Konturen der Messung, 3D-Ansicht = Körper der STEP): gemessen, mit 3D-Daten, kein Knickrahmen/Biegerohr."""
    return bool(not m.get("fehler") and m.get("profilform") and m.get("profilform") not in NICHT_KALKULIERT
                and m.get("_netz") and not m.get("_normteil") and not m.get("_knickrahmen")
                and m.get("_knick_von") is None and not m.get("biegerohr"))


def fase_zonen(m, laenge):
    """Bereiche (z von, z bis) an den Enden mit erkannter Fase (Hinweis der Messung „Ende A: Fase erkannt“): eine
    Fase reicht höchstens eine Wandstärke weit ins Rohr."""
    text, wand = str(m.get("hinweise") or ""), _wand(m)
    if wand <= 0:
        return ()
    zonen = []
    if f"Ende A: {FASE_HINWEIS}" in text:
        zonen.append((-0.5, wand + 0.5))
    if f"Ende B: {FASE_HINWEIS}" in text:
        zonen.append((laenge - wand - 0.5, laenge + 0.5))
    return tuple(zonen)


def gegenprobe_ursache(m):
    """Was die Abweichung der 3D-Gegenprobe erklärt (Zusatz zum Hinweis) oder ''."""
    from . import step_gegenprobe
    text = str(m.get("hinweise") or "")
    if MEHRERE_HINWEIS in text:
        return (". Ursache: der Körper enthält noch ein angeschweißtes Teil, das der Editor nicht aufbaut – mit "
                "„Aufteilen“ über der Liste trennen")
    if m.get("profilform") in step_gegenprobe.OFFEN:
        return (". Bei einem offenen Profil liegt das oft an anderen Kantenradien als im Stammdaten-Profil: prüfen, "
                "ob das Teil ein Kantteil ist (Spalte Art)")
    return ""


def _gegenproben_verteilt(offen, profile, d3):
    """Viele Rohre (Supportpaket Patrick 19.11.2026: 98 Teile, eine Minute bis zum Prüfdialog): die Gegenprobe der
    vergleichbaren Teile auf Hilfsprozessen (parallel.gegenproben, dieselbe Rechnung). Jedes Teil bekommt dort nur
    sein Profil (bzw. keins, wenn es keins gibt), damit nicht die ganzen Stammdaten übertragen werden. Ergebnis:
    {id(m): Ergebnis}; was fehlt, rechnet rohre_gegenprobe selbst."""
    from . import parallel, step_gegenprobe
    # offene Profile zählen mehr (Performance-Plan P4, Supportpaket 16.12.2026: 11 Teile 8,3 s ohne Verteilen)
    if sum(parallel.OFFEN_GEWICHT if m.get("profilform") in step_gegenprobe.OFFEN else 1 for m in offen) \
            < parallel.GEGENPROBE_AB:
        return {}
    teile, auftraege = [], []
    for m in offen:
        if m.get("profilform") not in step_gegenprobe.FORMEN + step_gegenprobe.OFFEN or not m.get("_netz") \
                or m.get("fehler"):
            continue                    # nicht vergleichbar: rohr_gegenprobe antwortet sofort None
        pid = m.get("_profil") or finde_profil(m, profile)
        eigen = {pid: profile[pid]} if pid and pid in profile else {}
        teile.append(m)
        auftraege.append((dict(m, _profil=pid) if pid and pid in profile else dict(m, _profil=None), eigen, d3))
    gewicht = sum(parallel.OFFEN_GEWICHT if m.get("profilform") in step_gegenprobe.OFFEN else 1 for m in teile)
    try:
        erg = parallel.gegenproben(auftraege, gewicht)
    except Exception:       # noqa: BLE001 – Hilfsprozesse sind nur schneller: sonst wie bisher selbst rechnen
        return {}
    return {id(teile[i]): e for i, e in erg.items()}


def rohre_gegenprobe(messwerte, profile, d3=False):
    """Vor dem Prüfdialog (wie kantteile_gegenprobe): Rohre und offene Profile, deren Editor-Modell auf 0,1 mm wie die
    STEP liegt, sind nicht mehr gelb, wenn sonst nur Anbauteile aus eigenen Körpern der Baugruppe offen sind (die
    stehen weiter in der Position unter „Anbauteile prüfen“) – Schlüssel _rohr_bestaetigt, Prüfstatus plausibel.
    Weicht das Modell ab, steht die Abweichung schon im Prüfdialog und das Teil ist gelb. Nur einmal je Teil
    (_rohr_gegenprobe). Ergebnis: Anzahl bestätigter Teile."""
    n = 0
    offen = [m for m in messwerte if "_rohr_gegenprobe" not in m and blech(m) is None]
    vorab = _gegenproben_verteilt(offen, profile, d3)
    for m in messwerte:
        if "_rohr_gegenprobe" in m or blech(m) is not None:
            continue
        erg = vorab[id(m)] if id(m) in vorab else rohr_gegenprobe(m, profile, d3)
        m["_rohr_gegenprobe"] = erg
        if erg is None:
            continue
        passt, text, _ = erg
        hinweise = [h.strip() for h in str(m.get("hinweise") or "").split(";") if h.strip()]
        m["hinweise"] = "; ".join(hinweise + [text])
        if not passt:
            m["pruefstatus"] = "prüfen"
            continue
        rest = [h for h in hinweise if not h.startswith(LESER_HINWEIS) and FASE_HINWEIS not in h
                and not (h.startswith("Anbauteil ") and "Anbau über" not in h)]
        if m.get("pruefstatus") == "prüfen" and not rest and not sperrt(m) and not dickwandig(m):
            m["pruefstatus"] = "plausibel"
            m["_rohr_bestaetigt"] = True
            n += 1
    return n


def blech_text(m):
    """Kurztext eines Blechs, z. B. 'Blech 500x300x5 mm' (kompakt, masstext)."""
    b = blech(m) or {}
    f = lambda x: dez(round(float(x or 0), 1))
    return f"{m.get('profilform')} {f(b.get('laenge'))}x{f(b.get('breite'))}x{f(b.get('dicke'))} mm"


FLACHSTAHL_BIS = 150.0      # mm, Vorgabe der Einstellung flachstahl_bis
FLACHSTAHL_LAENGE = 3.0     # Länge mindestens × Breite, Vorgabe der Einstellung step_flach_laenge


def flachstahl_passt(m, flach_bis=None, flach_laenge=None):
    """Ebenes Blech, das von der Größe her ein Flachstahl sein könnte (Patrick 03.11.2026: Flachstahl nur dann als
    Auswahl im Prüfdialog): gerade Längsseiten (ältere Messungen ohne diesen Wert: rechteckige Kontur), Breite bis
    flach_bis (Einstellung „Flachstahl bis“) und Länge mindestens flach_laenge × Breite."""
    b = blech(m)
    if not b or m.get("profilform") != "Blech":
        return False
    bis = FLACHSTAHL_BIS if flach_bis is None else float(flach_bis)
    faktor = FLACHSTAHL_LAENGE if flach_laenge is None else float(flach_laenge)
    gerade = b.get("laengsseiten_gerade")
    if gerade is None:
        gerade = b.get("kontur") == "rechteckig"
    laenge, breite = float(b.get("laenge") or 0), float(b.get("breite") or 0)
    return bool(gerade) and 0 < breite <= bis + 1e-6 and laenge >= faktor * breite - 1e-6


S235 = "S235"       # Rückfall für den Blech-Werkstoff, wenn nichts zugeordnet werden kann (Patrick 03.11.2026)


def _ws_stamm(text):
    """Stahlsorte ohne Rohr-Zusatz: 'S235JRH' -> 'S235JR', 'S355J2H' -> 'S355J2'."""
    t = (text or "").strip().upper().replace(" ", "")
    return t[:-1] if re.match(r"^[SE]\d{3}[A-Z0-9]*H$", t) else t


def blech_werkstoff_passend(rohr_ws, rohr_werkstoffe, blech_werkstoffe):
    """Blech-Werkstoff (ID aus blech_werkstoffe) passend zum Rohr-Werkstoff rohr_ws (ID aus rohr_werkstoffe) oder None:
    gleiche ID, gleiche Werkstoff-Nr. (1.4301 -> '1.4301 2B'), gleiche Stahlsorte (S235JRH -> S235JR), gleiche
    Festigkeit (S355J2H -> S355MC), sonst derselbe Werkstoff-Kategorie (Stahl: S235, sonst der erste)."""
    if not rohr_ws or not blech_werkstoffe:
        return None
    ids = sorted(blech_werkstoffe)
    if rohr_ws in blech_werkstoffe:
        return rohr_ws
    z = (rohr_werkstoffe or {}).get(rohr_ws) or {}
    norm = lambda x: (x or "").strip().upper().replace(" ", "")
    for schluessel in (z.get("werkstoff_nr"), rohr_ws):
        n = norm(schluessel)
        if n and re.match(r"^\d\.\d{4}$", n):
            for b in ids:
                if norm(b).startswith(n) or norm((blech_werkstoffe[b] or {}).get("bezeichnung")).startswith(n):
                    return b
    for name in (z.get("werkstoff"), rohr_ws):
        stamm = _ws_stamm(name)
        if not stamm or not re.match(r"^[SE]\d{3}", stamm):
            continue
        for b in ids:
            if norm(b).startswith(stamm):
                return b
        for b in ids:
            if norm(b).startswith(stamm[:4]):
                return b
    kat = z.get("kategorie")
    gleiche = [b for b in ids if kat and (blech_werkstoffe[b] or {}).get("kategorie") == kat]
    if gleiche:
        return next((b for b in gleiche if norm(b).startswith(S235)), gleiche[0])
    return None


def blech_werkstoff_s235(blech_werkstoffe, rohr_werkstoffe=None):
    """Rückfall S235: Blech-Werkstoff, der mit S235 beginnt (ohne Blech-Werkstoffe in den Stammdaten: der Rohr-Werkstoff
    mit S235); gibt es keinen, der erste Stahl bzw. der erste der Liste, ganz ohne Liste 'S235JR'."""
    for quelle in (blech_werkstoffe, rohr_werkstoffe):
        for b in sorted(quelle or ()):
            if b.upper().replace(" ", "").startswith(S235):
                return b
            if (((quelle or {}).get(b) or {}).get("werkstoff") or "").upper().startswith(S235):
                return b
        if quelle:          # Blech-Werkstoffe ohne S235: der erste Stahl, sonst der erste (muss in der Auswahl stehen)
            stahl = [b for b in sorted(quelle) if ((quelle.get(b) or {}).get("kategorie") or "") == "Stahl"]
            return (stahl or sorted(quelle))[0]
    return "S235JR"


def bleche_werkstoff_vorbelegen(messwerte, werkstoff, rohr_werkstoffe, blech_werkstoffe):
    """Werkstoff der Bleche an die übrigen Bauteile anpassen (Patrick 03.11.2026, Plan Frage 9-12 a): ein im
    Prüfdialog bzw. aus Anfrage/Formular gesetzter Werkstoff (_werkstoff, nicht automatisch) bleibt; sonst der
    häufigste Werkstoff der Rohre und Profile derselben Datei (ohne eigenen: die Vorgabe werkstoff aus Importprofil
    bzw. Einstellung), als passender Blech-Werkstoff (blech_werkstoff_passend); nichts Passendes: S235.
    Gesetzt werden _werkstoff, _ws_auto (der automatische Wert) und _ws_grund (Text für den Hinweis). Ohne
    Blech-Werkstoffe in den Stammdaten gilt der Rohr-Werkstoff selbst. Ergebnis: Anzahl angepasster Bleche."""
    from collections import Counter
    je_datei = {}
    for m in messwerte:
        if m.get("fehler") or blech(m) is not None or not m.get("profilform") or m.get("profilform") in \
                NICHT_KALKULIERT:
            continue
        w = m.get("_werkstoff", werkstoff)
        if w:
            je_datei.setdefault(m.get("datei"), Counter())[w] += 1
    n = 0
    for m in messwerte:
        if m.get("fehler") or blech(m) is None:
            continue
        if "_werkstoff" in m and m.get("_werkstoff") != m.get("_ws_auto"):
            continue            # selbst gewählt (oder bewusst leer): bleibt
        zaehler = je_datei.get(m.get("datei"))
        rohr = zaehler.most_common(1)[0][0] if zaehler else werkstoff
        quelle = "wie Rohre" if zaehler else "wie Vorgabe Rohre"
        if not blech_werkstoffe:
            ziel = rohr or blech_werkstoff_s235(None, rohr_werkstoffe)
        else:
            ziel = blech_werkstoff_passend(rohr, rohr_werkstoffe, blech_werkstoffe)
        if ziel:
            grund = f"Werkstoff {quelle} ({rohr})" if rohr != ziel else f"Werkstoff {quelle}"
        else:
            ziel = blech_werkstoff_s235(blech_werkstoffe, rohr_werkstoffe)
            grund = "Werkstoff Vorgabe S235 (nicht zuordenbar" + (f": {rohr})" if rohr else ")")
        m["_werkstoff"] = m["_ws_auto"] = ziel
        m["_ws_grund"] = grund
        n += 1
    return n


def unsicher(m):
    """Merkmale, die die Messung als unsicher bewertet (Spalte 'sicherheit', z. B. 'wandstaerke=unsicher')."""
    return [k for k, _, v in (x.partition("=") for x in (m.get("sicherheit") or "").split(";")) if v == "unsicher"]


def gewaehlt(m):
    """False, wenn das Teil im Prüfdialog abgewählt wurde (Schlüssel '_uebernehmen'). Ohne Entscheidung im Dialog
    werden Teile mit unsicherer Erkennung und Normteile (_normteil, importprofil.py) nicht übernommen (erst nach
    Bestätigung durch Anhaken)."""
    return m.get("_uebernehmen", not sperrt(m) and not m.get("_normteil")) is not False


def sperrt(m):
    """Unsichere Merkmale, die das Übernehmen ohne Bestätigung verhindern (unsicher ohne 'anbauteile', wenn nur eigene
    Körper der Baugruppe das Rohr berühren). Patrick 10.11.2026 (Messreihe an 18 Baugruppen, F2 a): im Schweißrahmen
    berührt fast jedes Rohr ein Blech oder einen Bolzen; ist dessen Art nicht sicher erkannt, blieb das ganze Rohr
    liegen (86 von 253), obwohl Profil, Länge und Konturen sicher gemessen sind. Das Rohr wird jetzt übernommen, die
    Ampel bleibt gelb, und die Anbauteile stehen wie bisher offen in der Position („Anbauteile prüfen“). Anbauteile,
    die mit dem Rohr zu einem Körper verschmolzen sind (Rohrprofil selbst unsicher), sperren weiter."""
    u = unsicher(m)
    if dickwandig(m):
        u = u + ["wandstaerke"] if "wandstaerke" not in u else u
    if m.get("_fase_bekannt") and "profil" in u:
        u = [x for x in u if x != "profil"]
    # Prüfwerte je Ende (29.11.2026) sind eine Gegenprobe: Konturen und Enden kommen trotzdem genau aus der STEP. Ein
    # Widerspruch macht die Ampel gelb und steht als Hinweis in der Position, hält das Teil aber nicht zurück.
    u = [x for x in u if x != "enden"]
    if "anbauteile" in u:
        from . import anbau
        if all(str(a.get("quelle") or "").startswith("Körper") for a in anbau.lesen(m.get("anbauteile"))
               if anbau.unsicher(a)) and "Anbau über" not in str(m.get("hinweise") or ""):
            u = [x for x in u if x != "anbauteile"]
    return u


WAND_DICK = 0.25        # Rohr: Wand ab so viel × kleineres Außenmaß = eher aus dem Vollen gedreht/gefräst als gelasert


def dickwandig(m):
    """Text, wenn ein Quadrat-, Rechteck- oder Rundrohr eine sehr dicke Wand hat (ab WAND_DICK × kleineres Außenmaß,
    z. B. 80 × 80 × 25 oder Ø30 × 10), sonst "". Solche Teile sind fast immer Fräs- bzw. Drehteile (Gehäuse, Buchse)
    und kamen als Rohr in den Editor, wo sie nicht zur STEP passten (Messreihe 10.11.2026): Ampel gelb, erst nach
    Bestätigen übernehmen (oder die Art im Prüfdialog umstellen)."""
    if m.get("profilform") not in ("Quadratrohr", "Rechteckrohr", "Rundrohr") or blech(m) is not None:
        return ""
    a, b, w = _z(m, "abm_a"), _z(m, "abm_b"), _z(m, "wandstaerke")
    klein = min(a, b) if b > 0 else a
    if klein <= 0 or w < WAND_DICK * klein - 1e-6:
        return ""
    return (f"sehr dicke Wand ({rechnen.zahl(w, 1)} mm bei {rechnen.zahl(klein, 1)} mm): Dreh- oder Frästeil? "
            "Art prüfen")


AMPEL_TEXT = {"gruen": "sicher erkannt", "gelb": "prüfen", "rot": "nicht übernehmbar"}
MERKMAL_TEXT = {"wandstaerke": "Wandstärke", "profil": "Profil", "laenge": "Länge", "konturen": "Konturen",
                "schneidweg": "Schneidweg", "art": "Art", "radius": "Radius", "abm_a": "Maß A", "abm_b": "Maß B"}


UNPLAUSIBEL_HINWEIS = "Maße unplausibel"      # wie step_messung/step_geometrie.UNPLAUSIBEL_HINWEIS


def unplausible_masse(m):
    """Hinweis der STEP-Messung „Maße unplausibel: Hülle … mm, Einheit laut Datei: m – nicht gemessen …“ oder ''
    (Körper größer als alles, was gefertigt wird: Datei in falscher Einheit; Systemaudit 29.11.2026, ST-01)."""
    for h in str(m.get("hinweise") or "").split(";"):
        if h.strip().startswith(UNPLAUSIBEL_HINWEIS):
            return h.strip()
    return ""


def ampel(m, profil_fehlt=False):
    """Wie sicher Art, Profil und Konturen nach dem STEP-Import erkannt sind (Optimierungsplan C1): ('gruen' | 'gelb'
    | 'rot', [Gründe]). Rot = nicht übernehmbar (Fehler, nicht messbar), gelb = von Hand prüfen (unsichere Messung,
    Prüfstatus prüfen, Normteil, Art von Hand geändert, Profil fehlt in den Stammdaten, Knickrahmen nicht
    verbindbar), sonst grün. profil_fehlt: gemessenes Profil steht nicht in den Stammdaten."""
    if m.get("fehler") or m.get("pruefstatus") == "nicht messbar":
        gross = unplausible_masse(m)        # falsche Einheit in der Datei (ST-01): der Grund statt „nicht messbar“
        return "rot", [m.get("fehler") or gross or "nicht messbar"]
    gruende = []
    # Rohr mit bestandener 3D-Gegenprobe (rohre_gegenprobe): nur noch, was auch das Übernehmen sperrt
    u = sperrt(m) if m.get("_rohr_bestaetigt") else unsicher(m)
    if u:
        gruende.append("Messung unsicher: " + ", ".join(MERKMAL_TEXT.get(x, x) for x in u))
    if m.get("pruefstatus") == "prüfen":
        gruende.append("nur nach den Maßen erkannt" if m.get("hinweise") is None or VON_HAND not in str(m.get("hinweise"))
                       else "von Hand nachgetragen")
    if m.get("_normteil"):
        gruende.append(f"Normteil ({m['_normteil']})")
    if dickwandig(m):
        gruende.append(dickwandig(m))
    if m.get("_form_gemessen") and m["_form_gemessen"] != m.get("profilform") and not m.get("_profil_regel"):
        gruende.append(f"Art von Hand geändert (gemessen {m['_form_gemessen']})")
    if profil_fehlt:
        gruende.append("Profil fehlt in den Stammdaten")
    if m.get("_knick_fehler"):
        gruende.append("Knickrahmen nicht verbindbar")
    if m.get("_fertigbarkeit"):         # Konstruktionsregeln der Maschine (fertigbarkeit.py): nur Hinweis, nie rot
        from .fertigbarkeit import gruende as fb_gruende
        gruende.extend(fb_gruende(m))
    if m.get("_plausibel"):             # Plausibilität der Messwerte (step_plausibel.py): nur Hinweis, nie rot
        from .step_plausibel import gruende as pl_gruende
        gruende.extend(pl_gruende(m))
    if ROHR_BLECH_HINWEIS in str(m.get("hinweise") or "") and m.get("profilform"):
        gruende.append("Rohr mit angeschweißtem Blech: „Aufteilen“ trennt Rohr und Blech")      # L1
    if m.get("_profil_regel") and m.get("_profil") and m["_profil"] != m["_profil_regel"]:
        gruende.append(f"Regel des Kunden: {m['_profil']} statt gemessen {m['_profil_regel']}")
    if gruende and m.get("_art_gelernt"):       # L3: gemerkte Art allein macht nicht gelb, nur zusammen mit anderem
        gruende.append(art_gelernt_text(m))
    if gruende and m.get("_geprueft") and not profil_fehlt and not m.get("_knick_fehler"):
        return "gruen", ["von Hand geprüft („Passt“): " + "; ".join(gruende)]     # M3
    if gruende:
        return "gelb", gruende
    if m.get("_art_gelernt"):                   # L3: grün, der Grund steht im Hinweis
        return "gruen", [art_gelernt_text(m)]
    return "gruen", ["Art, Profil und Konturen sicher erkannt"]


TOL_GLEICH = 0.2     # mm: Körper einer Baugruppe gelten als gleiches Teil, wenn alle Maße so nah beieinander liegen


def _rohrteil(m):
    """Rohr oder Profil, das eine eigene Zeile bzw. Position wird (Schenkel einer Knickverbindung nicht: sie gehen im
    ersten Schenkel auf, knickverbindung.py)."""
    return (not m.get("fehler") and bool(m.get("profilform")) and m.get("profilform") not in NICHT_KALKULIERT
            and _z(m, "laenge") > 0 and m.get("_knick_von") is None)


def _gleich(a, b):
    """Zwei gemessene Körper sind dasselbe Teil (Lage im Raum und vertauschte Enden egal)."""
    if a.get("profilform") != b.get("profilform") or bohrungen_text(a.get("bohrungen")) != bohrungen_text(b.get("bohrungen")):
        return False
    if a.get("_knickrahmen") != b.get("_knickrahmen"):       # Knickverbindung nur mit gleichem Rahmen
        return False
    if any(int(_z(a, n)) != int(_z(b, n)) for n in ("konturen", "innen_konturen", "gravur_konturen")):
        return False
    if any(abs(_z(a, n) - _z(b, n)) > TOL_GLEICH
           for n in ("abm_a", "abm_b", "wandstaerke", "laenge", "schneidweg", "innen", "gravur")):
        return False
    enden = [sorted([(x.get("ende_a_gerade") == "1", _z(x, "ende_a")), (x.get("ende_b_gerade") == "1", _z(x, "ende_b"))])
             for x in (a, b)]
    return all(ga == gb and abs(la - lb) <= TOL_GLEICH for (ga, la), (gb, lb) in zip(*enden))


def _blechteil(m):
    return not m.get("fehler") and blech(m) is not None


def _gleiches_blech(a, b):
    """Zwei gemessene Bleche sind dasselbe Teil: gleiche Art, Geometrie-Kennung und Maße (± TOL_GLEICH)."""
    ba, bb = blech(a), blech(b)
    return (a.get("profilform") == b.get("profilform") and ba.get("fingerabdruck") == bb.get("fingerabdruck")
            and all(abs(float(ba.get(n) or 0) - float(bb.get(n) or 0)) <= TOL_GLEICH
                    for n in ("laenge", "breite", "dicke")))


def gleiche_bleche(messwerte):
    """Gruppen gleicher Bleche je Datei: {Index des ersten Körpers: [Indizes aller gleichen Körper]}."""
    gruppen = {}
    for i, m in enumerate(messwerte):
        if not _blechteil(m):
            continue
        for erster, liste in gruppen.items():
            if messwerte[erster].get("datei") == m.get("datei") and _gleiches_blech(messwerte[erster], m):
                liste.append(i)
                break
        else:
            gruppen[i] = [i]
    return gruppen


VOLL = ("Rundstahl", "Vierkantstahl")      # Vollmaterial: Zukaufteil wie Bleche (vollmaterial.py, Schema 61)


def ist_voll(m):
    """Gemessenes Vollmaterial (Rund- oder Vierkantstahl) mit Abmessung und Länge, das ein Zukaufteil werden kann."""
    return (not m.get("fehler") and m.get("profilform") in VOLL and _z(m, "abm_a") > 0 and _z(m, "laenge") > 0
            and m.get("_knick_von") is None)


def voll_text(m):
    """Kurztext, z. B. 'Rundstahl Ø20 × 150 mm'."""
    from . import vollmaterial
    return f"{m.get('profilform')} {vollmaterial.masse_text(m.get('profilform'), _z(m, 'abm_a'), _z(m, 'laenge'))}"


def gleiche_voll(messwerte):
    """Gruppen gleicher Vollmaterial-Teile je Datei (Form, Abmessung, Länge ± TOL_GLEICH)."""
    gruppen = {}
    for i, m in enumerate(messwerte):
        if not ist_voll(m):
            continue
        for erster, liste in gruppen.items():
            e = messwerte[erster]
            if e.get("datei") == m.get("datei") and e.get("profilform") == m.get("profilform") and all(
                    abs(_z(e, n) - _z(m, n)) <= TOL_GLEICH for n in ("abm_a", "laenge")):
                liste.append(i)
                break
        else:
            gruppen[i] = [i]
    return gruppen


def gleiche_drehfraes(messwerte):
    """Gruppen gleicher Dreh- und Frästeile je Datei (Art und Fingerabdruck der Geometrie gleich)."""
    from . import drehfraes
    gruppen = {}
    for i, m in enumerate(messwerte):
        if not drehfraes.ist(m):
            continue
        d = drehfraes.daten(m)
        for erster, liste in gruppen.items():
            e = drehfraes.daten(messwerte[erster])
            if messwerte[erster].get("datei") == m.get("datei") and e.get("art") == d.get("art") and \
                    e.get("fingerabdruck") == d.get("fingerabdruck"):
                liste.append(i)
                break
        else:
            gruppen[i] = [i]
    return gruppen


def drehfraes_vorbelegen(messwerte, profile):
    """Nur nach den Maßen verdächtige Dreh-/Frästeile (kurzes dickwandiges Rohr, offenes Profil ohne Normmaß mit dicker
    Wand: 'nur_abmessung') werden wieder Rohr/Profil, wenn das Profil der Messung in den Stammdaten steht (Plan Frage
    3 a). Nur einmal je Teil (_df_vorbelegt), damit eine Wahl im Prüfdialog bleibt. Ergebnis: Anzahl umgestellter."""
    from . import drehfraes
    n = 0
    for m in messwerte:
        if m.get("_df_vorbelegt") or not drehfraes.ist(m):
            continue
        m["_df_vorbelegt"] = True
        alt = alternative(m)
        if (drehfraes.daten(m) or {}).get("nur_abmessung") and alt and finde_profil(alt, profile):
            if art_wechseln(m):
                m["_df_vorbelegt"] = True
                m["_df_zurueck"] = True
                n += 1
    return n


KANT_FORMEN = ("U-Profil", "C-Profil", "L-Profil")


def kantprofil_vorbelegen(messwerte, profile):
    """Kantteile mit Biegeradien (Blech gekantet) werden wieder Profil, wenn ihr Profil (L/U/C aus der Messung, keine
    Ersatzwerte) in den Stammdaten steht, z. B. ein Standard-Kantprofil 'U-Stahl 80x50x4' (Patrick 03.11.2026: „Kant-U/
    C/L als Standard“). Nur einmal je Teil (_kp_vorbelegt), damit eine Wahl im Prüfdialog bleibt. Ergebnis: Anzahl."""
    n = 0
    for m in messwerte:
        if m.get("_kp_vorbelegt") or m.get("fehler") or m.get("profilform") != "Blech gekantet":
            continue
        m["_kp_vorbelegt"] = True
        alt = alternative(m)
        # Winkel mit Biegeradius sind immer Kantteile (Patrick 03.11.2026 19:01), auch wenn das L in den Stammdaten steht
        if not alt or alt.get("profilform") not in ("U-Profil", "C-Profil") or \
                str(alt.get("ersatz") or "") in ("1", "True"):
            continue
        if finde_profil(alt, profile) and art_wechseln(m):
            m["_kp_vorbelegt"] = True
            m["_kp_zurueck"] = True
            n += 1
    return n


def teile_gruppen(messwerte, mit_blechen=True):
    """Rohrteile (gleiche_teile) und, mit_blechen, Bleche (gleiche_bleche), Vollmaterial (gleiche_voll) sowie Dreh- und
    Frästeile (gleiche_drehfraes) zusammen, nach erstem Index sortiert."""
    g = dict(gleiche_teile(messwerte))
    if mit_blechen:
        g.update(gleiche_bleche(messwerte))
        g.update(gleiche_voll(messwerte))
        g.update(gleiche_drehfraes(messwerte))
    return dict(sorted(g.items()))


def gleiche_teile(messwerte):
    """Gruppen gleicher Rohrteile je Datei: {Index des ersten Körpers: [Indizes aller gleichen Körper]}."""
    gruppen = {}
    for i, m in enumerate(messwerte):
        if not _rohrteil(m):
            continue
        for erster, liste in gruppen.items():
            if messwerte[erster].get("datei") == m.get("datei") and _gleich(messwerte[erster], m):
                liste.append(i)
                break
        else:
            gruppen[i] = [i]
    return gruppen


def mehrteilig(messwerte, mit_blechen=False):
    """STEP-Dateien mit mehreren Rohrteilen (mit_blechen: auch Blechen): {Datei: (Anzahl Körper, Anzahl verschiedene
    Teile)}."""
    out = {}
    for erster, liste in teile_gruppen(messwerte, mit_blechen).items():
        d = messwerte[erster].get("datei")
        n, v = out.get(d, (0, 0))
        out[d] = (n + len(liste), v + 1)
    return {d: nv for d, nv in out.items() if nv[0] > 1}


def satzname(datei):
    """Satzbezeichnung aus dem Dateinamen (ohne Endung)."""
    return Path(str(datei)).stem


def vorpruefung(messwerte, positionen, k):
    """(fehlende Profil-IDs, Anzahl Artikel, die schon im Angebot stehen) für die Rückfragen."""
    vorhanden = {str(p.get("artikel")) for p in positionen if p.get("artikel") not in (None, "")}
    fehlend, doppelt = [], 0
    for m in messwerte:
        if m.get("fehler") or not m.get("profilform") or not gewaehlt(m) or m.get("profilform") in NICHT_KALKULIERT:
            continue
        pid = m.get("_profil") or m.get("profil_id_vorschlag")
        fehlt = pid not in k.profile if m.get("_profil") else finde_profil(m, k.profile) is None
        if fehlt and pid and pid not in fehlend:
            fehlend.append(pid)
        if m.get("artikel") in vorhanden:
            doppelt += 1
    return fehlend, doppelt


def blech_gewicht(b, werkstoff_id, k, blech_werkstoffe=None):
    """Gewicht je Blech [kg] aus Volumen × Dichte des Werkstoffs (Blech-Werkstoffe, sonst Stammdaten der Rohre);
    None ohne bekannten Werkstoff."""
    w = (blech_werkstoffe or {}).get(werkstoff_id) or k.werkstoffe.get(werkstoff_id) if werkstoff_id else None
    dichte = (w or {}).get("dichte")
    vol = b.get("volumen") or (b.get("flaeche_netto") or 0) * (b.get("dicke") or 0)
    if not isinstance(dichte, (int, float)) or dichte <= 0 or not vol:
        return None
    return round(vol * dichte / 1e6, 3)          # mm³ × g/cm³ / 10⁶ = kg


def blech_richtpreis(b, wst, blech_daten, stueck=None):
    """Richtpreis je Stück [€] eines gemessenen Blechs wie im Blech-Editor (blech.aus_step) oder None (ohne
    Blech-Werkstoff, Daten oder Richtwerte)."""
    from . import blech as bl
    if not blech_daten or not wst or wst not in blech_daten.get("werkstoffe", {}):
        return None
    erg = bl.rechnen(bl.aus_step(b, wst, stueck), blech_daten["werkstoffe"], blech_daten.get("laserdaten") or [],
                     blech_daten.get("einst"))
    return erg["richtpreis"] if not erg["fehler"] else None


def _blech_position(m, b, wst, zukauf_liste, neue_artikel, k, blech_daten=None, stueck=None):
    """Zukaufartikel für ein Blech: im Prüfdialog gewählter Artikel (_blech_artikel), sonst eine Dublette (gleich)
    aus den vorhandenen bzw. in diesem Import neu angelegten Artikeln, sonst ein neuer Artikel; mit Blech-Werkstoff
    und blech_daten (Blech-Editor: werkstoffe, laserdaten, einst) bekommt er den Richtpreis als EK, sonst keinen.
    Ergebnis: (Verweis {artikel_id} bzw. {neu: Schlüssel}, Hinweistext)."""
    from . import zukauf
    gewaehlt_id = m.get("_blech_artikel")
    if isinstance(gewaehlt_id, int):
        a = next((x for x in zukauf_liste if x.get("id") == gewaehlt_id), None)
        if a is not None:
            return dict(artikel_id=gewaehlt_id), f"Zukaufartikel {a.get('bezeichnung')} (im Prüfdialog gewählt)" + (
                ", EK fehlt" if zukauf.ek_fehlt(a) else "")
    vorhandene = [x for x in zukauf_liste if x.get("id") is not None]
    gleich, aehnlich = zukauf.blech_dubletten(b, wst, vorhandene)
    if gleich:
        a = gleich[0]
        return dict(artikel_id=a["id"]), f"vorhandener Zukaufartikel {a.get('bezeichnung')}" + (
            ", EK fehlt" if zukauf.ek_fehlt(a) else "")
    neu_gleich, _ = zukauf.blech_dubletten(b, wst, [dict(x[0], status="aktiv", _schl=s_) for s_, x in neue_artikel.items()])
    if neu_gleich:
        schl = neu_gleich[0]["_schl"]
        return dict(neu=schl), f"Zukaufartikel {neu_gleich[0].get('bezeichnung')} (neu" + (
            ", EK = Richtpreis)" if neue_artikel[schl][1][0].get("preise") else ", EK fehlt)")
    werte, bezuege = zukauf.blech_artikel(b, wst, m.get("datei"))
    schl = f"neu{len(neue_artikel) + 1}"
    neue_artikel[schl] = (werte, bezuege)
    preis = blech_richtpreis(b, wst, blech_daten, stueck)
    if preis:
        bezuege[0]["preise"] = [dict(ab=1, preis=preis)]
    text = f"neuer Zukaufartikel {werte['bezeichnung']}, " + (
        f"EK = Richtpreis {preis:.2f} €".replace(".", ",") if preis else "EK fehlt")
    if aehnlich:
        text += f" (ähnlich: {', '.join(a.get('bezeichnung') or '' for a in aehnlich[:3])})"
    return dict(neu=schl), text


def _voll_position(m, form, abm, laenge, wst, zukauf_liste, neue_artikel):
    """Zukaufartikel für Vollmaterial: im Prüfdialog gewählter Artikel (_blech_artikel, gleiche Spalte wie bei
    Blechen), sonst ein gleicher vorhandener bzw. in diesem Import neu angelegter Artikel, sonst ein neuer (EK aus
    Gewicht × €/kg beim Speichern). Ergebnis: (Verweis {artikel_id} bzw. {neu: Schlüssel}, Hinweistext)."""
    from . import vollmaterial, zukauf
    gewaehlt_id = m.get("_blech_artikel")
    if isinstance(gewaehlt_id, int):
        a = next((x for x in zukauf_liste if x.get("id") == gewaehlt_id), None)
        if a is not None:
            return dict(artikel_id=gewaehlt_id), f"Zukaufartikel {a.get('bezeichnung')} (im Prüfdialog gewählt)" + (
                ", EK fehlt" if zukauf.ek_fehlt(a) else "")
    gleich, aehnlich = vollmaterial.dubletten(form, abm, laenge, wst, [x for x in zukauf_liste if x.get("id") is not None])
    if gleich:
        a = gleich[0]
        return dict(artikel_id=a["id"]), f"vorhandener Zukaufartikel {a.get('bezeichnung')}" + (
            ", EK fehlt" if zukauf.ek_fehlt(a) else "")
    neu_gleich, _ = vollmaterial.dubletten(form, abm, laenge, wst,
                                           [dict(x[0], status="aktiv", _schl=s_) for s_, x in neue_artikel.items()])
    if neu_gleich:
        return dict(neu=neu_gleich[0]["_schl"]), f"Zukaufartikel {neu_gleich[0].get('bezeichnung')} (neu)"
    werte, bezuege = vollmaterial.artikel(form, abm, laenge, wst, m.get("datei"))
    schl = f"neu{len(neue_artikel) + 1}"
    neue_artikel[schl] = (werte, bezuege)
    text = f"neuer Zukaufartikel {werte['bezeichnung']}, EK = Gewicht × €/kg" if wst else \
        f"neuer Zukaufartikel {werte['bezeichnung']}, EK fehlt (Werkstoff offen)"
    if aehnlich:
        text += f" (ähnlich: {', '.join(a.get('bezeichnung') or '' for a in aehnlich[:3])})"
    return dict(neu=schl), text


def _drehfraes_position(m, d, wst, zukauf_liste, neue_artikel, dichte, df_einst=None, stueck=None):
    """Zukaufartikel für ein Dreh-/Frästeil: im Prüfdialog gewählter Artikel (_blech_artikel), sonst ein gleicher
    vorhandener bzw. in diesem Import neu angelegter (Fingerabdruck, Werkstoff), sonst ein neuer; mit df_einst
    (Einstellungen Dreh-/Frästeil-Richtpreis) bekommt ein neuer Artikel den Richtpreis für die Stückzahl als EK
    (drehfraes_preis, Hinweis „Fremdangebot einholen“), sonst keinen. Ein vorhandener Artikel behält seinen EK
    (Plan Richtpreis Frage 5 a). Ergebnis: (Verweis {artikel_id} bzw. {neu: Schlüssel}, Hinweistext)."""
    from . import drehfraes, zukauf
    gewaehlt_id = m.get("_blech_artikel")
    if isinstance(gewaehlt_id, int):
        a = next((x for x in zukauf_liste if x.get("id") == gewaehlt_id), None)
        if a is not None:
            return dict(artikel_id=gewaehlt_id), f"Zukaufartikel {a.get('bezeichnung')} (im Prüfdialog gewählt)" + (
                ", EK fehlt" if zukauf.ek_fehlt(a) else "")
    gleich, aehnlich = drehfraes.dubletten(d, wst, [x for x in zukauf_liste if x.get("id") is not None])
    if gleich:
        a = gleich[0]
        return dict(artikel_id=a["id"]), f"vorhandener Zukaufartikel {a.get('bezeichnung')}" + (
            ", EK fehlt" if zukauf.ek_fehlt(a) else "")
    neu_gleich, _ = drehfraes.dubletten(d, wst, [dict(x[0], status="aktiv", _schl=s_)
                                                 for s_, x in neue_artikel.items()])
    if neu_gleich:
        return dict(neu=neu_gleich[0]["_schl"]), f"Zukaufartikel {neu_gleich[0].get('bezeichnung')} (neu)"
    werte, bezuege = drehfraes.artikel(d, wst, m.get("datei"), dichte)
    schl = f"neu{len(neue_artikel) + 1}"
    neue_artikel[schl] = (werte, bezuege)
    preis = None
    if df_einst is not None:
        from . import drehfraes_preis
        preis = drehfraes_preis.richtpreis(d, wst, df_einst, stueck or 1)
    if preis:
        bezuege[0]["preise"] = [dict(ab=1, preis=preis)]
        werte["beschreibung"] = "; ".join(x for x in (werte.get("beschreibung"), drehfraes_preis.HINWEIS) if x)
        text = f"neuer Zukaufartikel {werte['bezeichnung']} (Kategorie {werte['kategorie']}), EK = Richtpreis " \
               f"{preis:.2f} € ({drehfraes_preis.HINWEIS})".replace(".", ",", 1)
    else:
        text = f"neuer Zukaufartikel {werte['bezeichnung']} (Kategorie {werte['kategorie']}), EK fehlt: beim " \
               "Lieferanten anfragen"
    if aehnlich:
        text += f" (ähnlich: {', '.join(a.get('bezeichnung') or '' for a in aehnlich[:3])})"
    return dict(neu=schl), text


NORMTEIL_KATEGORIE = "Normteile"        # Zukaufartikel-Kategorie der Normteil-Preisliste (N6, Patrick 07.11.2026)
NORMTEIL_TYP = "Normteil"


def normteil_name(m):
    """Bezeichnung eines Normteils für die Preisliste: aus der Geometrie (Kugel Ø8,73, Mutter/Schraube SW 19, Gewinde-
    stange Ø12,7 × 100 mit Mutter SW 19) bzw. der Bauteilname aus dem CAD (ISO 4032 M12)."""
    if m.get("_normteil_bezeichnung"):         # im Prüfdialog abgetrennt (Aufteilen, N3)
        return m["_normteil_bezeichnung"]
    from . import drehfraes
    d = drehfraes.daten(m) or {}
    art = d.get("normteil")
    if m.get("_normteil") and art and m["_normteil"] != art:    # Begriff im CAD-Namen (ISO 4032 M12) geht vor
        art = None
    if art:
        text = next((x for x in d.get("merkmale") or () if str(x).startswith("Normteil: ")), f"Normteil: {art}")
        name = text[len("Normteil: "):]
        if "Gewindestange" in art and d.get("laenge"):
            name += f" × {round(float(d['laenge']), 1):g}".replace(".", ",")
        return name
    name = str(m.get("bauteil") or m.get("artikel") or "Normteil").strip()
    return name.split(":")[0].strip() or "Normteil"


def _normteil_position(m, zukauf_liste, neue_artikel):
    """Zukaufartikel der Normteil-Preisliste (Kategorie Normteile, gleiche Bezeichnung) bzw. neu ohne EK (gelb, wie
    Dreh-/Frästeile: unter Zukaufartikel „EK eintragen …“). Ergebnis: (Verweis, Bezeichnung, Hinweistext)."""
    from . import zukauf
    name = normteil_name(m)
    schl_name = name.casefold()
    for a in zukauf_liste or ():
        if a.get("id") is not None and a.get("status") != "archiviert" and \
                (a.get("bezeichnung") or "").strip().casefold() == schl_name:
            return dict(artikel_id=a["id"]), name, f"Normteil aus der Preisliste ({name})" + (
                ", EK fehlt: unter Zukaufartikel eintragen" if zukauf.ek_fehlt(a) else "")
    # PART-004: gleiche Merkmale unter anderer Schreibweise (ISO 4017 M8x20 = DIN 933 M8 x 20)
    from . import normteil
    mm = normteil.merkmale(name)
    a = normteil.finden([a for a in zukauf_liste or () if a.get("id") is not None], mm)
    if a:
        return dict(artikel_id=a["id"]), a.get("bezeichnung") or name, \
            f"Normteil aus der Preisliste ({a.get('bezeichnung')}, gleiche Norm und Größe wie {name})" + (
                ", EK fehlt: unter Zukaufartikel eintragen" if zukauf.ek_fehlt(a) else "")
    for s_, (w, _) in neue_artikel.items():
        if w.get("artikeltyp") == NORMTEIL_TYP and ((w.get("bezeichnung") or "").casefold() == schl_name
                                                    or normteil.schluessel(mm) and normteil.gleich(w, mm)):
            return dict(neu=s_), w.get("bezeichnung") or name, f"Normteil {name} (neu in diesem Import)"
    werte = dict(bezeichnung=name, kategorie=NORMTEIL_KATEGORIE, einheit="Stück", status="aktiv",
                 **{f: v for f, v in mm.items() if v not in (None, "")},
                 aufschlag_quelle="Kategorie", angebotstext="nein", rest_lager="nein", kombiniert="nein",
                 artikeltyp=NORMTEIL_TYP, herkunft="STEP-Import", step_datei=m.get("datei") or None,
                 beschreibung="Normteil aus dem STEP-Import; EK einmal eintragen, dann gilt er für alle Angebote")
    schl = f"neu{len(neue_artikel) + 1}"
    neue_artikel[schl] = (werte, [dict(lieferant=None, bevorzugt="ja", preiseinheit=1, preise=[])])
    return dict(neu=schl), name, f"Normteil {name} neu in der Preisliste (Zukaufartikel, Kategorie " \
                                 f"{NORMTEIL_KATEGORIE}), EK fehlt: unter Zukaufartikel eintragen"


def _drehfraes_ok(m):
    """Dreh-/Frästeil übernehmen? Wie Bleche: abgewählt nie, mit Prüfstatus 'prüfen' erst nach Anhaken."""
    if m.get("_uebernehmen") is False:
        return False
    if m.get("pruefstatus") == "prüfen" and m.get("_uebernehmen") is not True:
        return None
    return True


def _drehfraes_text(m):
    from . import drehfraes
    return drehfraes.text(m)


def eindeutige_artikel(messwerte):
    """Gleiche Artikelnummer für verschiedene Körper eines Imports (Bauteilname im CAD mehrfach vergeben, z. B. 77
    Körper „Rohr“): ab dem zweiten verschiedenen Teil mit Zusatz -2, -3 … (gleiche Teile mit gleichem Namen bleiben eine
    Position, uebernehmen zählt ihre Stückzahl zusammen). Sonst galt jeder weitere Körper als „steht schon im Angebot“
    und nur einer wurde übernommen (Patrick 26.10.2026). Gleiche Messwerte ergeben immer dieselben Nummern, ein
    zweiter Import derselben Dateien erkennt die Artikel also wieder."""
    vergeben = {str(m.get("artikel")) for m in messwerte if m.get("artikel") not in (None, "")}
    gruppe = {i: e for e, liste in teile_gruppen(messwerte).items() for i in liste}
    gesehen = set()         # schon vergebene Nummern dieses Imports
    zugeteilt = {}          # (Name, Gruppe gleicher Teile) -> Nummer: gleiche Teile gleichen Namens dieselbe Nummer
    for i, m in enumerate(messwerte):
        art = m.get("artikel")
        if art in (None, ""):
            continue
        art = str(art)
        schl = (art, gruppe.get(i, ("einzeln", i)))
        if schl in zugeteilt:
            m["artikel"] = zugeteilt[schl]      # dasselbe Teil mehrfach verbaut (eine Position)
            continue
        if art in gesehen:
            n = 2
            while f"{art}-{n}" in vergeben:
                n += 1
            art = f"{art}-{n}"
            vergeben.add(art)
            m["artikel"] = art
        gesehen.add(art)
        zugeteilt[schl] = art
    return messwerte


def uebernehmen(messwerte, positionen, k, gewinde_zeilen, maschine, werkstoff=None, stueck=None,
                neue_profile=False, erneut=False, jetzt=None, saetze=(), zukauf_liste=None, fliessloch_laser=None,
                bohren_laser=None, blech_daten=None, d3=False, anbau_weglassen=True, biegerohr_faktor=None, zusatz_katalog=None,
                drehfraes_einst=None):
    """Messwerte in Positionen umsetzen. Ergebnis: dict(positionen=[neue Positionen], profile=[neue Profile],
    protokoll=[Zeilen wie PROTOKOLL], bericht=[Text je Teil]).
    saetze = Dateinamen, deren Körper als Satz übernommen werden: Satz = Dateiname, gleiche Körper werden eine
    Position mit 'Stück je Satz' = Anzahl, stueck zählt dann Sätze (Stückzahl = Sätze × Stück je Satz).
    Werte aus dem Prüfdialog je Teil (vor werkstoff/stueck): _uebernehmen (False = nicht übernehmen), _stueck,
    _werkstoff, _profil (Profil-ID statt des Abgleichs mit den Stammdaten). Bei gleichen Körpern eines Satzes
    gelten die Werte des ersten. Aus dem Prüfdialog (Feld 'Sätze'): _saetze > 0 macht die Datei zum Satz (zusätzlich
    zu saetze), _stueck = Sätze, _je_satz = Stück je Satz (leer = Anzahl gleicher Körper).

    Bleche (Plan 4 b): mit zukauf_liste (Zukaufartikel der Datenbank, z. B. db.zukauf_artikel_liste()) wird jedes
    gewählte Blech eine Position der Art Zukaufteil mit einem Zukaufartikel (vorhandene Dublette oder neu, ohne EK).
    Der Werkstoff kommt aus dem Prüfdialog (_werkstoff, ein Blech-Werkstoff); ohne Wahl passt ihn
    bleche_werkstoff_vorbelegen an die Rohre der Datei an, sonst S235 (Patrick 03.11.2026); mit blech_daten (werkstoffe, laserdaten, einst des Blech-Editors) bekommt ein neuer Artikel den Richtpreis
    als EK. Bleche mit
    Prüfstatus 'prüfen' (z. B. gekantet) werden erst nach Bestätigung im Prüfdialog übernommen. Die Positionen tragen
    _zukauf = {artikel_id} bzw. {neu: Schlüssel}; neue Artikel stehen im Ergebnis unter zukauf_neu {Schlüssel:
    (Werte, Einkaufsbedingungen)}, der Aufrufer legt sie an und trägt die Zukaufteile ein (Menge 1 je Teil).
    Ohne zukauf_liste werden Bleche wie bisher nicht übernommen.
    d3 bzw. je Teil _d3 (Häkchen 3D-Schnittbearbeitung im Prüfdialog): Gehrungen und schräge Bohrungen in 3D
    (rechner_eingaben); ohne Häkchen bekommen Teile mit schrägen Bohrungen den Hinweis „3D prüfen“.
    Knickrahmen (Prüfdialog bzw. Messung mit knick_schenkel, knickverbindung.py): eine Position mit dem gestreckten
    Rohr aller Schenkel.
    Biegerohre (Messung mit Block 'biegerohr'): Länge und Konturen auf das gestreckte Rohr mit biegerohr_faktor
    (Faktor neutrale Faser, Vorgabe 1,0) umgerechnet, Block in technik; mit zusatz_katalog (Zeilen der Zusatzarbeiten)
    die Zusatzarbeit 'Biegen' mit der Zahl der Biegungen als Menge."""
    jetzt = jetzt or datetime.datetime.now().replace(microsecond=0)
    from . import knickverbindung
    fasen_vorbelegen(messwerte, k.profile)
    if zukauf_liste is not None:        # wie im Prüfdialog: Kantteil, dessen Faltung zur STEP passt, ist plausibel
        from . import tempo
        with tempo.abschnitt("STEP: Gegenprobe Kantteile"):
            kantteile_gegenprobe(messwerte)
    from . import tempo
    with tempo.abschnitt("STEP: Gegenprobe Rohre"):
        rohre_gegenprobe(messwerte, k.profile, d3)
    for m in messwerte:     # Knickrahmen aus einem Körper ohne Prüfdialog: mit den Vorgaben verbinden
        if m.get("profilform") in ("Quadratrohr", "Rechteckrohr") and m.get("_knick_von") is None:
            knickverbindung.koerper_vorbereiten(m)
    gewinde = [(g["gewinde"], g["kernloch"]) for g in gewinde_zeilen
               if g.get("gewinde") and isinstance(g.get("kernloch"), (int, float))] or KERNLOCH
    (klein, mittel), vorgabe = rechnen.kontur_grenzen(maschine)
    grenz_hinweis = f"Konturgrenzen Vorgabe {klein:g}/{mittel:g} mm (Maschine ohne Werte)" if vorgabe else ""
    profile = dict(k.profile)
    vorhanden = {str(p.get("artikel")) for p in positionen if p.get("artikel") not in (None, "")}
    eindeutige_artikel(messwerte)
    diesmal = {}            # Artikel -> Position aus diesem Import (gleiches Teil mit gleichem Namen: Stück addieren)
    pos_max = max((p["pos"] for p in positionen if isinstance(p.get("pos"), (int, float))), default=0)
    naechste = int(pos_max) + 10
    neu, neue_prof, protokoll, bericht = [], [], [], []
    saetze = set(saetze or ()) | {m.get("datei") for m in messwerte if m.get("_saetze")}
    mit_blechen = zukauf_liste is not None
    if mit_blechen:         # Werkstoff der Bleche wie die Rohre der Datei, sonst S235 (ohne Prüfdialog genauso)
        drehfraes_vorbelegen(messwerte, profile)
        kantprofil_vorbelegen(messwerte, profile)
        bleche_werkstoff_vorbelegen(messwerte, werkstoff, k.werkstoffe, (blech_daten or {}).get("werkstoffe"))
    neue_artikel = {}
    satz_teile = {}         # Datei -> [(Position eines Satzes, Knoten je Körper)] für Schweißbaugruppen
    gruppe_von = {}         # Index -> Index des ersten gleichen Körpers (nur in Sätzen)
    for erster, liste in teile_gruppen(messwerte, mit_blechen).items():
        if messwerte[erster].get("datei") in saetze:
            for i in liste:
                gruppe_von[i] = erster
    gruppen = {e: [i for i, g in gruppe_von.items() if g == e] for e in set(gruppe_von.values())}
    ergebnis = {}           # Index des ersten Körpers -> Ziel-Pos. (None = nicht übernommen)
    ziele = {}
    anbauteil_von = anbau_von(messwerte)
    for i, m in enumerate(messwerte):
        if m.get("fehler"):
            protokoll.append([jetzt, m.get("datei")] + [None] * 27 + ["FEHLER: " + m["fehler"]])
            bericht.append(f"{m.get('datei')}: FEHLER: {m['fehler']}")
            continue
        art = m.get("artikel")
        hinweise = [h for h in [m.get("hinweise")] if h]
        vorschlag = gewinde_vorschlag(m.get("bohrungen"), gewinde)
        enden = konturen_enden(m)
        # Wandstärke für die Konturklassen wie später im Angebot: Profil der Stammdaten, sonst die Messung
        pr = profile.get(m.get("_profil") or finde_profil(m, profile))
        regel = rechnen.kontur_regel(maschine, rechnen.wand_schneiden(pr) if pr else
                                     max(_wand(m), wand_max(m) or 0) or None)
        kl = rechnen.konturklassen([(g, lg) for _, g, lg in enden] + _paare(m.get("innen_liste")), regel)
        kl = [[kl[f"{n}_n"], kl[f"{n}_mm"]] for n in ("klein", "mittel", "gross")]
        if grenz_hinweis and (m.get("innen_liste") or enden):
            hinweise.append(grenz_hinweis)
        ziel, pid = None, None
        if m.get("profilform") and m.get("profilform") not in NICHT_KALKULIERT:
            gemessen = profil_vorschlag(m, profile)
            pid = m.get("_profil") or finde_profil(m, profile)
            if m.get("_profil") and pid != gemessen:
                hinweise.append(f"Profil im Prüfdialog geändert (gemessen {gemessen or m['profilform']})")
                abw = profil_abweichung(m, profile.get(pid))
                if abw:
                    hinweise.append(abw)
            if pid is None or pid not in profile:
                pid = pid or m.get("profil_id_vorschlag") or None
                if neue_profile and pid and rp_profile.daten(pid):
                    p = rp_profile.stammdaten_zeile(rp_profile.daten(pid))
                    neue_prof.append(p)
                    profile[pid] = p
                    hinweise.append("RP-Profil aus der Bibliothek in Stammdaten angelegt")
                elif neue_profile and pid and m.get("_profil") and pid != gemessen and _aus_name(pid):
                    # von Hand ein anderes Profil eingetippt (Patrick 25.10.2026: Winkel 33x30x6 → 60x40x6): Maße
                    # aus dem Namen, nicht aus der Messung – sonst hieße das Profil 60x40x6 und hätte 33x30x6
                    p = dict(_aus_name(pid), profil_id=pid, bemerkung="aus STEP-Import angelegt (Maße aus dem "
                             "Namen), bitte prüfen")
                    neue_prof.append(p)
                    profile[pid] = p
                    hinweise.append("Profil neu in Stammdaten angelegt (Maße aus dem Namen)")
                    abw = profil_abweichung(m, p)
                    if abw:
                        hinweise.append(abw)
                elif neue_profile and pid:
                    p = dict(profil_id=pid, form=m["profilform"], a=round(profil_masse(m)[0], 2),
                             b=round(profil_masse(m)[1], 2) if m["profilform"] in MIT_B else None,
                             wand=round(_wand(m), 2), wand_max=wand_max(m), flaeche_manuell=round(_z(m, "flaeche"), 1),
                             bemerkung="aus STEP-Import angelegt, bitte prüfen")
                    neue_prof.append(p)
                    profile[pid] = p
                    hinweise.append("Profil neu in Stammdaten angelegt")
                else:
                    hinweise.append("Profil fehlt in Stammdaten")
        erster = gruppe_von.get(i)
        satz = satzname(m.get("datei")) if erster is not None else None
        if erster is not None and erster != i:
            ziel = ergebnis[erster]
            hinweise.append(f"gleich wie {messwerte[erster].get('artikel')}" + (f" (Satz {satz})" if ziel else ""))
        elif m.get("_knick_von") is not None:
            hinweise.append(f"Schenkel des Knickrahmens {messwerte[m['_knick_von']].get('artikel')} (nicht einzeln "
                            "übernommen)")
        elif m.get("profilform") in (GRAVURKOERPER, NAHTKOERPER, GEWINDEFLAECHE):
            hinweise.append("nicht übernommen: kein eigenes Teil")
        elif mit_blechen and m.get("_normteil") and m.get("_uebernehmen") is True and art in diesmal:
            erst, stk = diesmal[art], m.get("_stueck", stueck)      # dasselbe Normteil noch einmal: Stückzahl dazu
            if erst.get("stueck") and stk:
                erst["stueck"] += stk
            ziel = erst["pos"]
            hinweise.append(f"gleich wie {art}, Stückzahl zu Pos. {ziel} addiert")
        elif mit_blechen and m.get("_normteil") and m.get("_uebernehmen") is True:
            # Normteil (Schraube, Mutter, Kugel) als Zukaufteil zum Preis der Normteil-Liste (N6, Patrick 07.11.2026)
            from .angebot import ZUKAUFTEIL
            stk = m.get("_stueck", stueck)
            verweis, name, text = _normteil_position(m, zukauf_liste, neue_artikel)
            p = dict(pos=naechste, art=ZUKAUFTEIL, artikel=art, bezeichnung=name, stueck=stk or None,
                     _zukauf=verweis)
            if m.get("_netz"):
                p["_netz"] = netz_mit_lagen(messwerte, gruppen.get(i) or [i])
            hinweise.append(f"Zukaufteil: {text}")
            if satz:
                anzahl = int(m.get("_je_satz") or len(gruppen[i]))
                p["satz"], p["je_satz"] = satz, anzahl
                p["stueck"] = stk * anzahl if stk else None
                hinweise.append(f"Satz {satz}, {anzahl} Stück je Satz")
                satz_teile.setdefault(m.get("datei"), []).append((p, [messwerte[j].get("knoten") for j in gruppen[i]]))
            neu.append(p)
            ziel = naechste
            diesmal[art] = p
            naechste += 10
        elif m.get("_normteil") and m.get("_uebernehmen") is not True:
            hinweise.append(f"nicht übernommen: Normteil ({m.get('bauteil')}, Begriff {m['_normteil']})")
        elif m.get("profilform") in BLECHE and not (mit_blechen and blech(m)):
            hinweise.append(f"nicht übernommen: {blech_text(m)} ist kein Rohrlaserteil")
        elif i in anbauteil_von and m.get("_anbau_weglassen", anbau_weglassen) and m.get("_uebernehmen") is not True:
            hinweise.append(f"nicht übernommen: Anbauteil von {anbauteil_von[i]} (nur Gravur auf dem Rohr)")
        elif m.get("profilform") in BLECHE and (m.get("_uebernehmen") is False or (
                m.get("pruefstatus") == "prüfen" and m.get("_uebernehmen") is not True)):
            hinweise.append(f"nicht übernommen: {blech_text(m)}" + (" im Prüfdialog abgewählt" if "_uebernehmen" in m
                                                                     else " ungeprüft (Prüfstatus prüfen), im Prüfdialog bestätigen"))
        elif m.get("profilform") in BLECHE and art in diesmal:        # dasselbe Teil noch einmal: Stückzahl dazu
            erst, stk = diesmal[art], m.get("_stueck", stueck)
            if erst.get("stueck") and stk:
                erst["stueck"] += stk
            ziel = erst["pos"]
            hinweise.append(f"gleich wie {art}, Stückzahl zu Pos. {ziel} addiert")
        elif m.get("profilform") in BLECHE and art in vorhanden and not erneut:
            hinweise.append("übersprungen: Artikel steht schon im Angebot")
        elif m.get("profilform") in BLECHE:
            from .angebot import ZUKAUFTEIL
            b = blech(m)
            wst = m.get("_werkstoff") or None       # Prüfdialog bzw. wie die Rohre (bleche_werkstoff_vorbelegen)
            stk = m.get("_stueck", stueck)
            verweis, text = _blech_position(m, b, wst, zukauf_liste, neue_artikel, k, blech_daten, stk)
            # Eingaben des Blech-Editors (Doppelklick öffnet ihn); ein Richtpreis als EK wird gemerkt, damit die
            # Staffeln ihn vom EK des Einkaufs unterscheiden
            preise = neue_artikel[verweis["neu"]][1][0].get("preise") if "neu" in verweis else None
            from . import blech as bl
            technik = bl.speichern(dict(bl.aus_step(b, wst, stk), richtpreise=[dict(ab=1, preis=preise[0]["preis"])]
                                        if preise else []))
            from .zukauf import blech_bezeichnung
            p = dict(pos=naechste, art=ZUKAUFTEIL, artikel=art,
                     bezeichnung=blech_bezeichnung(b.get("laenge"), b.get("breite"), b.get("dicke"), wst),
                     werkstoff_id=wst if wst in k.werkstoffe else None, laenge=round(float(b.get("laenge") or 0), 1),
                     stueck=stk or None, gewicht_teil=blech_gewicht(b, wst, k, (blech_daten or {}).get("werkstoffe")),
                     technik=technik, _zukauf=verweis)
            if m.get("_netz"):
                p["_netz"] = netz_mit_lagen(messwerte, gruppen.get(i) or [i])
            hinweise.append(f"Zukaufteil: {text}")
            _blech_gewinde(p, m, gewinde, hinweise)
            from . import tempo
            with tempo.abschnitt("STEP: Gegenprobe Blech"):
                gp = blech_gegenprobe(b)
            if gp:
                hinweise.append(gp)
            if not wst:
                hinweise.append("Werkstoff offen")
            elif wst == m.get("_ws_auto") and m.get("_ws_grund"):
                hinweise.append(f"{m['_ws_grund']}: {wst}")
            if satz:
                anzahl = int(m.get("_je_satz") or len(gruppen[i]))
                p["satz"], p["je_satz"] = satz, anzahl
                p["stueck"] = stk * anzahl if stk else None
                hinweise.append(f"Satz {satz}, {anzahl} Stück je Satz")
                satz_teile.setdefault(m.get("datei"), []).append((p, [messwerte[j].get("knoten") for j in gruppen[i]]))
            # Prüfstatus je Merkmal mit Rohdaten (Wettbewerbsvergleich P0-3); Profil im Prüfdialog geändert = Korrektur
            p["step_merkmale"] = step_pruefung.speicherwert(m, vorschlag, jetzt)
            if m.get("_profil") and pid != profil_vorschlag(m, profile):
                p["step_merkmale"] = step_pruefung.korrektur(p["step_merkmale"], "profil_id",
                                                             profil_vorschlag(m, profile) or m.get("profilform"), pid,
                                                             jetzt)
            neu.append(_zusatz_wahl(p, m, zusatz_katalog))
            ziel = naechste
            diesmal[art] = p
            naechste += 10
        elif mit_blechen and ist_voll(m) and m.get("_uebernehmen") is False:
            hinweise.append(f"nicht übernommen: {voll_text(m)} im Prüfdialog abgewählt")
        elif mit_blechen and ist_voll(m) and art in diesmal:        # dasselbe Teil noch einmal: Stückzahl dazu
            erst, stk = diesmal[art], m.get("_stueck", stueck)
            if erst.get("stueck") and stk:
                erst["stueck"] += stk
            ziel = erst["pos"]
            hinweise.append(f"gleich wie {art}, Stückzahl zu Pos. {ziel} addiert")
        elif mit_blechen and ist_voll(m) and art in vorhanden and not erneut:
            hinweise.append("übersprungen: Artikel steht schon im Angebot")
        elif mit_blechen and ist_voll(m):       # Vollmaterial: Zukaufteil mit Zusatzarbeit Sägen (Plan Vollmaterial)
            from . import vollmaterial
            from .angebot import ZUKAUFTEIL
            form, abm, lg = m["profilform"], round(_z(m, "abm_a"), 2), round(_z(m, "laenge"), 1)
            alt_hinweis = f"{form}: wird noch nicht kalkuliert, Konturen nicht ausgewertet"   # aus der Messung
            hinweise[:] = [x for x in (h.replace(alt_hinweis, "").strip("; ,") for h in hinweise) if x]
            # Konturen misst die STEP-Messung bei Vollmaterial nicht: Bohrungen/Gewinde nicht still übergehen
            hinweise.append("Bohrungen/Gewinde nicht ausgewertet, bitte prüfen (ggf. als Zusatzarbeit)")
            wst = m.get("_werkstoff", werkstoff) or None
            stk = m.get("_stueck", stueck)
            verweis, text = _voll_position(m, form, abm, lg, wst, zukauf_liste, neue_artikel)
            dichte = (k.werkstoffe.get(wst) or {}).get("dichte") if wst else None
            p = dict(pos=naechste, art=ZUKAUFTEIL, artikel=art, bezeichnung=vollmaterial.bezeichnung(form, abm, lg, wst),
                     werkstoff_id=wst if wst in k.werkstoffe else None, laenge=lg, stueck=stk or None,
                     gewicht_teil=vollmaterial.gewicht(form, abm, lg, dichte), _zukauf=verweis)
            saegen = vollmaterial.saegen_zusatz(zusatz_katalog, quelle="STEP-Import") \
                if zusatz_katalog is not None else None
            if saegen:
                p["zusatz"] = saegen
            elif zusatz_katalog is not None:
                hinweise.append(f"Zusatzarbeit '{vollmaterial.ZUSATZ_SAEGEN}' fehlt in den Stammdaten")
            if m.get("_netz"):
                p["_netz"] = netz_mit_lagen(messwerte, gruppen.get(i) or [i])
            hinweise.append(f"Zukaufteil: {text}")
            if m.get("biegerohr"):
                hinweise.append("gebogen: Länge = gestreckte Länge, Biegen von Hand ergänzen")
            if not wst:
                hinweise.append("Werkstoff offen")
            if satz:
                anzahl = int(m.get("_je_satz") or len(gruppen[i]))
                p["satz"], p["je_satz"] = satz, anzahl
                p["stueck"] = stk * anzahl if stk else None
                hinweise.append(f"Satz {satz}, {anzahl} Stück je Satz")
                satz_teile.setdefault(m.get("datei"), []).append((p, [messwerte[j].get("knoten") for j in gruppen[i]]))
            # Prüfstatus je Merkmal mit Rohdaten (Wettbewerbsvergleich P0-3); Profil im Prüfdialog geändert = Korrektur
            p["step_merkmale"] = step_pruefung.speicherwert(m, vorschlag, jetzt)
            if m.get("_profil") and pid != profil_vorschlag(m, profile):
                p["step_merkmale"] = step_pruefung.korrektur(p["step_merkmale"], "profil_id",
                                                             profil_vorschlag(m, profile) or m.get("profilform"), pid,
                                                             jetzt)
            neu.append(_zusatz_wahl(p, m, zusatz_katalog))
            ziel = naechste
            diesmal[art] = p
            naechste += 10
        elif mit_blechen and m.get("profilform") in DREHFRAES and _drehfraes_ok(m) is not True:
            hinweise.append(f"nicht übernommen: {_drehfraes_text(m)}" + (" im Prüfdialog abgewählt" if
                            "_uebernehmen" in m else " ungeprüft (Prüfstatus prüfen), im Prüfdialog bestätigen"))
        elif mit_blechen and m.get("profilform") in DREHFRAES and art in diesmal:     # dasselbe Teil noch einmal
            erst, stk = diesmal[art], m.get("_stueck", stueck)
            if erst.get("stueck") and stk:
                erst["stueck"] += stk
            ziel = erst["pos"]
            hinweise.append(f"gleich wie {art}, Stückzahl zu Pos. {ziel} addiert")
        elif mit_blechen and m.get("profilform") in DREHFRAES and art in vorhanden and not erneut:
            hinweise.append("übersprungen: Artikel steht schon im Angebot")
        elif mit_blechen and m.get("profilform") in DREHFRAES:      # Dreh-/Frästeil: Zukaufteil (Patrick 03.11.2026)
            from . import drehfraes
            from .angebot import ZUKAUFTEIL
            d = drehfraes.daten(m)
            wst = m.get("_werkstoff", werkstoff) or None
            stk = m.get("_stueck", stueck)
            dichte = (k.werkstoffe.get(wst) or {}).get("dichte") if wst else None
            verweis, text = _drehfraes_position(m, d, wst, zukauf_liste, neue_artikel, dichte, drehfraes_einst,
                                                stk * int(m.get("_je_satz") or len(gruppen.get(i) or [i]))
                                                if stk and satz else stk)
            p = dict(pos=naechste, art=ZUKAUFTEIL, artikel=art, bezeichnung=drehfraes.bezeichnung(d, wst),
                     werkstoff_id=wst if wst in k.werkstoffe else None, laenge=d.get("laenge"), stueck=stk or None,
                     gewicht_teil=drehfraes.fertiggewicht(d, dichte), _zukauf=verweis)
            if drehfraes_einst is not None:       # Richtpreis-Dialog: Messung und Eingaben an der Position
                from . import drehfraes_preis
                e_df = drehfraes_preis.aus_step(d, wst, stk or 1)
                if "EK = Richtpreis" in text:
                    pr = next((b["preise"][0]["preis"] for b in neue_artikel.get(verweis.get("neu"), ({}, [{}]))[1]
                               if b.get("preise")), None)
                    if pr:
                        e_df["richtpreise"] = [dict(ab=1, preis=pr)]
                p["technik"] = drehfraes_preis.speichern(e_df)
            if m.get("_netz"):
                p["_netz"] = netz_mit_lagen(messwerte, gruppen.get(i) or [i])
            hinweise.append(f"Zukaufteil: {text}")
            hinweise.append(f"{drehfraes.text(m)}: nicht gelasert")
            if not wst:
                hinweise.append("Werkstoff offen")
            if satz:
                anzahl = int(m.get("_je_satz") or len(gruppen[i]))
                p["satz"], p["je_satz"] = satz, anzahl
                p["stueck"] = stk * anzahl if stk else None
                hinweise.append(f"Satz {satz}, {anzahl} Stück je Satz")
                satz_teile.setdefault(m.get("datei"), []).append((p, [messwerte[j].get("knoten") for j in gruppen[i]]))
            p["step_merkmale"] = step_pruefung.speicherwert(m, vorschlag, jetzt)
            neu.append(_zusatz_wahl(p, m, zusatz_katalog))
            ziel = naechste
            diesmal[art] = p
            naechste += 10
        elif m.get("profilform") in NICHT_KALKULIERT:
            hinweise.append(f"nicht übernommen: {m['profilform']} wird noch nicht kalkuliert")
        elif not gewaehlt(m):
            hinweise.append(f"nicht übernommen: Erkennung unsicher ({', '.join(sperrt(m) or unsicher(m))}), im Prüfdialog "
                            "bestätigen" if "_uebernehmen" not in m else "nicht übernommen: im Prüfdialog abgewählt")
        elif art in diesmal:        # dasselbe Teil noch einmal (gleicher Name, gleiche Messung): Stückzahl dazu
            erst, stk = diesmal[art], m.get("_stueck", stueck)
            if erst.get("stueck") and stk:
                erst["stueck"] += stk
            ziel = erst["pos"]
            hinweise.append(f"gleich wie {art}, Stückzahl zu Pos. {ziel} addiert")
        elif art in vorhanden and not erneut:
            hinweise.append("übersprungen: Artikel steht schon im Angebot")
        elif _z(m, "laenge") <= 0 or not m.get("profilform"):
            hinweise.append("nicht übernommen: kein Rohrteil erkannt")
        else:
            wst = m.get("_werkstoff", werkstoff)
            stk = m.get("_stueck", stueck)
            form = (profile.get(pid) or {}).get("form") or m.get("profilform")
            enden_n = sum(1 for n in ("ende_a", "ende_b") if _z(m, n) > 0)
            p = dict(pos=naechste, artikel=art, profil_id=pid, werkstoff_id=wst or None, **(
                         dict(bezeichnung=m["_bezeichnung"]) if m.get("_bezeichnung") else {}),
                     laenge=round(_z(m, "laenge"), 1), stueck=stk or None,
                     schneidweg=round(_z(m, "schneidweg"), 1),
                     einstiche=int(_z(m, "konturen")) + (rechnen.einstiche_ende(form) - 1) * enden_n,
                     innen=round(_z(m, "innen"), 1), gravur=round(_z(m, "gravur"), 1),
                     bohrungen=bohrungen_text(m.get("bohrungen")) or None, gewinde_vorschlag=vorschlag or None)
            if m.get("_netz"):                 # 3D-Ansicht; speichert der Aufrufer nach position_neu
                p["_netz"] = netz_mit_lagen(messwerte, gruppen.get(i) or [i])
            p.update(gehrungen(m))
            # 3D (Häkchen im Prüfdialog, Vorgabe an, wenn die Maschine 3D kann; Patrick 24.10.2026) gilt nur für Teile
            # mit Schnitten, die nicht senkrecht zur Oberfläche stehen; die anderen bleiben 2D
            gehr_3d, bohr_3d = kandidaten_3d(m)
            mit_3d = bool(m.get("_d3", d3)) and bool(gehr_3d or bohr_3d or sonder_3d(m))
            rechner = rechner_eingaben(m, form, (profile.get(pid) or {}).get("a") or m.get("abm_a"),
                                       (profile.get(pid) or {}).get("b") or m.get("abm_b"), mit_3d)
            br = biegerohr.lesen(m.get("biegerohr"))
            if br and rechner:      # Konturen von der Mittellinie auf das gestreckte Rohr
                biegerohr.technik_umrechnen(rechner, br, biegerohr_faktor)
            if bohr_3d and not mit_3d:
                hinweise.append(f"3D prüfen: {bohr_3d} schräge Bohrung{'en' if bohr_3d > 1 else ''}, ohne "
                                "3D-Schnittbearbeitung als 2D gerechnet")
            sonst_3d = max(0, schraege_konturen(m) - (sonder_3d(m) if mit_3d else 0))     # mit 3D gerechnet: kein Hinweis
            if sonst_3d:
                hinweise.append(f"3D prüfen: {sonst_3d} Kontur{'en' if sonst_3d > 1 else ''} nicht senkrecht zur "
                                "Oberfläche, als 2D gerechnet")
            wie_step = bool(m.get("_wie_step")) and wie_step_moeglich(m)
            if wie_step:        # Wahl im Prüfdialog (Paket 2): wie gemessen, ohne neu aufgebautes Editor-Modell
                rechner = None
                hinweise.append(WIE_STEP_HINWEIS)
            if rechner and m.get("profilform") in ovalprofile.NUR_STEP_MODELL:
                hinweise.append(f"{m['profilform']}: der Editor kennt nur das Hüllrechteck, 3D-Ansicht im Editor aus der "
                                "STEP; Schneidweg und Konturen wie gemessen")
            if rechner:
                p["technik"] = json.dumps(rechner, ensure_ascii=False)     # Konturen für Skizze und Rechner
            if _z(m, "ende_a"):
                p["a_gerade"] = "ja" if m.get("ende_a_gerade") == "1" else "nein"
                p["a_schnitt"] = round(_z(m, "ende_a"), 1)
            if _z(m, "ende_b"):
                p["b_gerade"] = "ja" if m.get("ende_b_gerade") == "1" else "nein"
                p["b_schnitt"] = round(_z(m, "ende_b"), 1)
            neu_enden = enden_neu(m, profile.get(pid), rechner)
            if neu_enden:   # anderes Profil als gemessen bzw. RP-Profil: Enden mit der gemessenen Form neu gerechnet
                for x, lg in neu_enden["laengen"].items():
                    p[f"{x}_schnitt"] = round(lg, 1)
                p["schneidweg"] = round(p["schneidweg"] + neu_enden["differenz"], 1)
                hinweise += neu_enden["hinweise"]
            neu_fenster = fenster_neu(m, dict(profile[pid], profil_id=pid)) if m.get("_profil") and profile.get(pid) \
                else None
            if neu_fenster:     # offenes Rohr, anderes Rohr gewählt: Fenster über der offenen Seite umgerechnet
                diff, text = neu_fenster
                p["schneidweg"] = round(p["schneidweg"] + diff, 1)
                p["innen"] = round(max(p["innen"] + diff, 0.0), 1)
                kl[2][1] = max(kl[2][1] + diff, 0.0)
                hinweise.append(text)
            d_innen = sum(_z(z_, "gemessen") - _z(z_, "gemessen_step") for z_ in (rechner or {}).get("konturen") or ()
                          if z_.get("umriss_step") and z_.get("gemessen_step"))
            if abs(d_innen) >= 0.05:    # schräge Kontur ohne 3D: an der Innenkante 90° (Patrick 25.11.2026)
                p["schneidweg"] = round(p["schneidweg"] + d_innen, 1)
                p["innen"] = round(max(p["innen"] + d_innen, 0.0), 1)
            if rechner and profile.get(pid):      # Konturen für das Profil der Position (Profil von Hand geändert)
                from .schneidweg import konturen_umstellen
                rechner_neu, h_k, d_s, d_g = konturen_umstellen(rechner, dict(profile[pid], profil_id=pid))
                if h_k:
                    p["technik"] = json.dumps(rechner_neu, ensure_ascii=False)
                    p["schneidweg"] = round(p["schneidweg"] + d_s, 1)
                    p["innen"] = round(max(p["innen"] + d_s, 0.0), 1)
                    if abs(d_g) >= 0.05:
                        p["gravur"] = round(max(p["gravur"] + d_g, 0.0), 1)
                    hinweise += h_k
                elif not neu_enden and not neu_fenster and gleiches_profil(m, profile[pid]):
                    # Gegenprobe: das Modell des Editors liegt wie die STEP (Patrick 30.10.2026, Übergabe absichern)
                    from . import step_gegenprobe, tempo
                    with tempo.abschnitt("STEP: Gegenprobe Rohr"):
                        ab = step_gegenprobe.abweichung(m, profile[pid], vergleich_wie_step(rechner), p["laenge"])
                        fasen = fase_zonen(m, p["laenge"])
                        if ab and fasen and step_gegenprobe.hinweis(*ab) and \
                                profile[pid].get("form") in step_gegenprobe.FORMEN:
                            # Fase am Ende wird nicht gelasert: wie vor dem Prüfdialog (rohr_gegenprobe) nicht
                            # vergleichen, sonst stand an der Position eine Abweichung, die der Prüfdialog nicht
                            # zeigte (Befund T09/REF08)
                            ohne_fase = step_gegenprobe.abweichung(m, profile[pid], vergleich_wie_step(rechner),
                                                                   p["laenge"], fasen)
                            if ohne_fase and not step_gegenprobe.hinweis(*ohne_fase):
                                ab = ohne_fase
                    if ab:
                        p["_step_abweichung"] = round(ab[0], 2)
                        h = step_gegenprobe.hinweis(*ab)
                        if h:
                            hinweise.append(h)
            n_ges = (stk or 0) * (int(m.get("_je_satz") or len(gruppen[i])) if satz else 1)
            sch = schalen(m) if schalen_gewaehlt(m) and n_ges >= 2 else None      # nur wenn die Stückzahl reicht
            if sch and (neu_enden or neu_fenster):  # anderes Rohr gewählt: Schalenschnitt passt nicht mehr zur Messung
                hinweise.append("Halbschalen: anderes Rohr gewählt, Schalen je Umfang bitte von Hand prüfen")
                sch = None
            if sch:     # mehrere Schalen aus einem Rohrumfang (Patrick 25.10.2026, „Rundrohr alle a“), je Stück
                anteil = float(sch["schale_grad"]) / 360.0                  # eine Schale, ganz freigeschnitten
                a_s, b_s = _z(m, "ende_a") * anteil, _z(m, "ende_b") * anteil
                fenster = max((lg for _, lg in _paare(m.get("innen_liste"))), default=0.0)
                kanten = float(sch["schale_schnitt"]) - a_s - b_s - max(_z(m, "innen") - fenster, 0.0)
                p.update(je_umfang=int(sch["je_umfang"]), schneidweg=round(float(sch["schale_schnitt"]), 1),
                         a_schnitt=round(a_s, 1), b_schnitt=round(b_s, 1),
                         innen=round(max(_z(m, "innen") - fenster, 0.0) + kanten, 1))
                kl[2][1] = max(kl[2][1] - fenster + kanten, 0.0)
                hinweise.append(f"Halbschalen: {sch['je_umfang']} je Rohrumfang ({dez(sch['schale_grad'])}°, "
                                f"{dez(sch['luft'])} mm Luft), je Schale ganz freigeschnitten; Rohrstücke = Stückzahl "
                                f"÷ {sch['je_umfang']}")
            for name, (n, l) in zip(("klein", "mittel", "gross"), kl):
                p[f"{name}_n"], p[f"{name}_mm"] = n, round(l, 1)
            if m.get("innen_liste") or enden:
                p["konturen"] = rechnen.konturen_text(_paare(m.get("innen_liste")), enden)
                p["kontur_grenzen"] = rechnen.grenzen_text(regel)
            m_bild = m
            if m.get("_knickrahmen") and profile.get(pid):     # Knickverbindung: gestrecktes Rohr aller Schenkel
                m_bild = _knick_uebernehmen(p, m, messwerte, dict(profile[pid], profil_id=pid), form,
                                            bool(m.get("_d3", d3)), regel,
                                            gewinde, maschine, zusatz_katalog, hinweise)
            # Gewinde-Vorschläge, Senkungen, Fließlochbohrungen, Bohren (< 0,7 × Wand): offen bis 'Bohrungen prüfen'
            # (bohrbild.py), erst dann die Zusatzarbeiten Senken, Flowdrill, Bohren
            bild = bohrbild.aus_messung(m_bild, gewinde, fliessloch_laser or bohrbild.GRAVUR,
                                        regel[4] if len(regel) >= 5 else None, bohren_laser)
            if m.get("_zeichnung_text"):        # Zeichnung: Gewinde/Flowdrill an die Bohrungen (Patrick 03.11.2026)
                from . import zeichnung_hinweise as zh
                zh_liste = zh.lesen(m["_zeichnung_text"])
                hinweise.extend(zh.bohrbild_abgleich(bild, zh_liste, m_bild, gewinde,
                                                    m.get("_zeichnung_quelle") or "Zeichnung"))
                p["_zeichnung_text"], p["_zeichnung_quelle"] = m["_zeichnung_text"], m.get("_zeichnung_quelle")
                p["_reiben"] = zh.reiben_anzahl(zh_liste) or None      # GEO-010: Bohrungen mit Passung
            if bild:
                p.update(bohrbild.anwenden(p, bild))
                p["bohrungen"] = "; ".join(filter(None, [p.get("bohrungen"), bohrbild.text(bild)])) or None
                if any(z["art"] != "Bohrung" for z in bild):
                    hinweise.append(bohrbild.text(bild) + ": im Angebot mit 'Bohrungen prüfen' bestätigen")
            if br:
                p["laenge"] = round(biegerohr.laenge(br, biegerohr_faktor), 1)
                hinweise.append(f"Biegerohr: {biegerohr.kurz(br, biegerohr_faktor)}; Biegedaten im Schneidweg-Rechner "
                                "prüfen")
                kat = {z.get("name"): z for z in zusatz_katalog or ()}
                n = len(biegerohr.biegungen(br))
                if biegerohr.ZUSATZ_BIEGEN in kat:
                    p["zusatz"] = json.dumps([dict(name=biegerohr.ZUSATZ_BIEGEN, menge=n, preis=None, text=None,
                                                   quelle="STEP-Import",
                                                   stand=rechnen.zusatz_stand(kat[biegerohr.ZUSATZ_BIEGEN]))],
                                             ensure_ascii=False)
                elif zusatz_katalog is not None:
                    hinweise.append(f"Zusatzarbeit '{biegerohr.ZUSATZ_BIEGEN}' fehlt in den Stammdaten")
            # Anbauteile (nicht gelasert, nur Gravur): Liste mit Prüfstatus; unsichere im Angebot prüfen
            liste = anbau.lesen(m.get("anbauteile"))
            if liste:
                p["anbauteile"] = anbau.schreiben(liste)
                hinweise.append("Anbauteile: " + anbau.kurz(liste)
                                + (" – im Angebot mit 'Anbauteile prüfen' bestätigen" if anbau.offen(liste) else ""))
            if satz:
                anzahl = int(m.get("_je_satz") or len(gruppen[i]))
                p["satz"], p["je_satz"] = satz, anzahl
                p["stueck"] = stk * anzahl if stk else None
                hinweise.append(f"Satz {satz}, {anzahl} Stück je Satz"
                                + (f" (Körper {', '.join(messwerte[j].get('koerper') for j in gruppen[i])})" if anzahl > 1 else ""))
                satz_teile.setdefault(m.get("datei"), []).append((p, [messwerte[j].get("knoten") for j in gruppen[i]]))
            # Prüfstatus je Merkmal mit Rohdaten (Wettbewerbsvergleich P0-3); Profil im Prüfdialog geändert = Korrektur
            p["step_merkmale"] = step_pruefung.speicherwert(m, vorschlag, jetzt)
            if m.get("_profil") and pid != profil_vorschlag(m, profile):
                p["step_merkmale"] = step_pruefung.korrektur(p["step_merkmale"], "profil_id",
                                                             profil_vorschlag(m, profile) or m.get("profilform"), pid,
                                                             jetzt)
            neu.append(_zusatz_wahl(p, m, zusatz_katalog))
            ziel = naechste
            diesmal[art] = p
            naechste += 10
        if erster == i:
            ergebnis[i] = ziel
        ziele[i] = ziel         # je Körper, für den Importbericht
        abm_b = round(_z(m, "abm_b"), 2)
        protokoll.append([jetzt, m.get("datei"), int(_z(m, "koerper")), m.get("profilform"), round(_z(m, "abm_a"), 2),
                          abm_b or None, round(_z(m, "wandstaerke"), 2), round(_z(m, "flaeche"), 1),
                          round(_z(m, "laenge"), 1), round(_z(m, "schneidweg"), 1), int(_z(m, "konturen")),
                          "ja" if m.get("ende_a_gerade") == "1" else "nein", round(_z(m, "ende_a"), 1),
                          "ja" if m.get("ende_b_gerade") == "1" else "nein", round(_z(m, "ende_b"), 1),
                          round(_z(m, "innen"), 1), int(_z(m, "innen_konturen")), round(_z(m, "gravur"), 1),
                          int(_z(m, "gravur_konturen")), bohrungen_text(m.get("bohrungen")) or None, vorschlag or None,
                          kl[0][0], round(kl[0][1], 1), kl[1][0], round(kl[1][1], 1), kl[2][0], round(kl[2][1], 1),
                          pid, ziel, "; ".join(hinweise) or None])
        bericht.append(f"{art}: " + (f"Pos. {ziel}" if ziel else "nicht übernommen") +
                       (", " + "; ".join(hinweise) if hinweise else ", OK"))
    naechste = _baugruppen_anlegen(messwerte, satz_teile, neu, bericht, naechste, stueck)
    from .schneidweg import ursprung_merken
    for p in neu:           # Importstand merken: Editor „Zurücksetzen → wie aus STEP“ (Patrick 03.11.2026)
        if p.get("technik"):
            p["technik"] = ursprung_merken(p["technik"])
    # importbericht: Zusammenfassung je Datei (Paket 2), steht im Fenster vor dem Bericht je Teil
    return dict(positionen=neu, profile=neue_prof, protokoll=protokoll, bericht=bericht, zukauf_neu=neue_artikel,
                satz_daten=_satz_stoesse(messwerte, satz_teile), importbericht=importbericht(messwerte, ziele))


def importbericht(messwerte, ergebnis=None):
    """Importbericht je STEP-Datei (CAD-Entwicklungsplan Paket 2, Patrick 12.11.2026): eine Zeile mit Anzahl Körper,
    Arten, übernommen/nicht übernommen, Erkennungs-Ampel, Ergebnis der 3D-Gegenprobe, Geometriequalität (ungültige
    Körper, Einheit) und Werkstoff laut STEP. ergebnis: {Index: Pos.} aus uebernehmen (ohne: nur die Erkennung)."""
    from collections import Counter
    dateien = {}
    befunde = next((m["_import_befunde"] for m in messwerte if m.get("_import_befunde")), [])
    for i, m in enumerate(messwerte):
        dateien.setdefault(m.get("datei") or "", []).append(i)
    out = []
    for datei, ind in dateien.items():
        ms = [messwerte[i] for i in ind]
        arten = Counter()
        for m in ms:
            form = m.get("profilform")
            arten["nicht messbar" if m.get("fehler") or not form else
                  "Zukaufteile (Normteile)" if m.get("_normteil") else
                  "Bleche/Kantteile" if form in BLECHE else
                  "Dreh-/Frästeile" if form in DREHFRAES else
                  "Vollmaterial" if form in ("Rundstahl", "Vierkantstahl") else
                  "Rohre/Profile"] += 1
        farbe = Counter(ampel(m)[0] for m in ms)
        proben = [m.get("_rohr_gegenprobe") or m.get("_kant_gegenprobe") for m in ms]
        passt = sum(1 for g in proben if g and g[0])
        ab = [g for g in proben if g and not g[0]]
        ungueltig = sum(1 for m in ms if str(m.get("gueltig") or "1") not in ("1", "True", "ja"))
        einheit = sorted({str(m.get("einheit")) for m in ms if m.get("einheit")})
        teile = [f"{len(ms)} Körper", ", ".join(f"{n} {a}" for a, n in arten.most_common())]
        if ergebnis is not None:
            ja = sum(1 for i in ind if ergebnis.get(i))
            teile.append(f"übernommen {ja}, nicht übernommen {len(ms) - ja}")
        teile.append(f"Erkennung {farbe.get('gruen', 0)} sicher, {farbe.get('gelb', 0)} prüfen, "
                     f"{farbe.get('rot', 0)} nicht übernehmbar")
        if passt or ab:
            mm = [g[2] for g in ab if len(g) > 2 and g[2] is not None]
            teile.append(f"3D-Gegenprobe {passt} wie die STEP" + (
                f", {len(ab)} mit Abweichung" + (f" (bis {dez(round(max(mm), 1))} mm)" if mm else "")
                if ab else ""))
        teile.append("Geometrie: " + (f"{ungueltig} Körper ungültig" if ungueltig else "alle Körper gültig")
                     + (f", Einheit {'/'.join(einheit)}" if einheit else ""))
        ws = Counter(m["_werkstoff_step"] for m in ms if m.get("_werkstoff_step"))
        if ws:
            teile.append("Werkstoff laut STEP: " + ", ".join(f"{w} ({n}×)" for w, n in ws.most_common(4)))
        out.append(f"Importbericht {datei}: " + "; ".join(teile))
    out.extend(f"Import {b['datei']}: {b['text']}" for b in befunde if b.get("stufe") == "Hinweis")
    return out


HERKUNFT = "step_herkunft"


def nur_koerper(messwerte, h, p=None):
    """Messwerte des Körpers einer Position („Art ändern …“): nach step_herkunft h (Datei, Körper), sonst nach der
    Artikelnummer der Position p; nichts gefunden: alle (der Prüfdialog zeigt dann die ganze Datei)."""
    if h:
        out = [m for m in messwerte if (not h.get("name") or m.get("datei") == h["name"])
               and int(_z(m, "koerper") or 1) == int(h.get("koerper") or 1)]
        if out:
            return out
    art = str((p or {}).get("artikel") or "")
    out = [m for m in messwerte if art and m.get("artikel") == art]
    return out or messwerte



def herkunft_merken(p, m):
    """STEP-Datei und Körper der Position in technik (step_herkunft = {datei, koerper, name}) merken: „Art ändern …“
    misst das Teil später daraus neu (Patrick 04.11.2026). Nur, wenn technik ein JSON-Objekt ist."""
    if not m.get("_pfad") and not m.get("datei"):
        return p
    try:
        d = json.loads(p["technik"]) if p.get("technik") else None
    except (TypeError, ValueError):
        return p
    if not isinstance(d, dict):
        return p
    d[HERKUNFT] = dict(datei=str(m.get("_pfad") or ""), name=m.get("datei") or "", koerper=int(_z(m, "koerper") or 1),
                       art=art_gruppe(m))
    p["technik"] = json.dumps(d, ensure_ascii=False)
    return p


def herkunft(p):
    """step_herkunft der Position (dict) oder None."""
    try:
        d = json.loads(p.get("technik") or "")
    except (TypeError, ValueError):
        return None
    h = d.get(HERKUNFT) if isinstance(d, dict) else None
    return h if isinstance(h, dict) else None


def _zusatz_wahl(p, m, katalog):
    """Zusatzarbeiten, die im Prüfdialog für das Teil gewählt sind (m['_zusatz'] = Namen, Plan Angebotsablauf V4),
    an die Zusatzarbeiten der Position anhängen (Preisstand aus den Stammdaten; schon vorhandene bleiben)."""
    herkunft_merken(p, m)
    fase_vorschlag(p, m, katalog)
    biegen_vorschlag(p, m, katalog)
    namen = [n for n in m.get("_zusatz") or () if n]
    kat = {z.get("name"): z for z in katalog or ()}
    if not namen or not kat:
        return p
    liste = rechnen.zusatz_liste(p)
    da = {e["name"] for e in liste}
    liste += [dict(name=n, menge=None, preis=None, text=None, quelle="STEP-Import", stand=rechnen.zusatz_stand(kat[n]))
              for n in dict.fromkeys(namen) if n in kat and n not in da]
    if liste:
        p["zusatz"] = json.dumps(liste, ensure_ascii=False)
    return p


FASE_JE_M, FASE_JE_ENDE = "Schweißfase je m", "Schweißfase anfasen"


def fase_vorschlag(p, m, katalog):
    """GEO-012 (Plan Phase 3 und 4): Fase an den Enden aus der STEP-Messung (fase_zonen) als gelber Vorschlag der
    Zusatzarbeit „Schweißfase je m“ (€/m, Menge = Außenumfang × angefaste Enden) in p['arbeitsgaenge']['erkannt'];
    ohne diese Zusatzarbeit „Schweißfase anfasen“ (€/Stück, Menge = Enden). Erst mit ✓ gerechnet. Ohne Katalog,
    ohne Fase oder schon vorhandene Zusatzarbeit: nichts."""
    aktiv = {z.get("name") for z in katalog or () if z.get("name") and z.get("aktiv") != "nein"}
    enden = [e for e in ("A", "B") if f"Ende {e}: {FASE_HINWEIS}" in str(m.get("hinweise") or "")]
    if not enden or not aktiv or not fase_zonen(m, _z(m, "laenge") or 0.0):
        return p
    from . import optimierung
    try:
        a_, b_ = profil_masse(m)
        u = optimierung.umfang(m.get("profilform"), a_, b_ or a_, _wand(m), wand_flansch=wand_max(m))
    except Exception:           # noqa: BLE001 – unbekannte Profilform: je Ende statt je m
        u = 0.0
    wo = " und ".join(f"Ende {e}" for e in enden)
    if FASE_JE_M in aktiv and u and u > 0:
        name, menge = FASE_JE_M, round(u / 1000 * len(enden), 3)
        wort = f"Fase erkannt an {wo}: {len(enden)} × Umfang {u:.0f} mm".replace(".", ",")
    elif FASE_JE_ENDE in aktiv:
        name, menge, wort = FASE_JE_ENDE, len(enden), f"Fase erkannt an {wo}"
    else:
        return p
    if name in {e["name"] for e in rechnen.zusatz_liste(p)}:
        return p
    try:
        d = json.loads(p.get("arbeitsgaenge") or "{}")
    except (TypeError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    liste = [e for e in d.get("erkannt") or () if isinstance(e, dict) and e.get("name")]
    if name not in {e["name"] for e in liste}:
        liste.append(dict(name=name, quelle="STEP", wort=wort, text=None, menge=menge))
        d["erkannt"] = liste
        p["arbeitsgaenge"] = json.dumps(d, ensure_ascii=False)
    return p


BIEGEN_HINWEIS = "Gebogenes Rohr abgewickelt"     # wie step_kerbbiegen.HINWEIS


def _biegen_name(katalog):
    """Aktive Zusatzarbeit fürs Biegen: „Biegen“ (Vorbelegung, € je Biegung), sonst eine mit „bieg“ im Namen oder
    Erkennungswort (z. B. „Rohr biegen“), oder None."""
    from .stammdaten import ZUSATZ_BIEGEN
    for z in katalog or ():
        if z.get("name") == ZUSATZ_BIEGEN and z.get("aktiv") != "nein":
            return ZUSATZ_BIEGEN
    for z in katalog or ():
        if z.get("aktiv") != "nein" and z.get("name") and "bieg" in (
                str(z.get("name")) + " " + str(z.get("erkennung") or "")).lower():
            return z["name"]
    return None


def biegen_vorschlag(p, m, katalog):
    """Plan B5 (gebogene Rohre abwickeln, Patrick 17.11.2026): ein abgewickeltes Rohr (step_kerbbiegen) schlägt die
    Zusatzarbeit fürs Biegen gelb vor, Menge = Anzahl Biegungen (€/Stück je Biegung), erst mit ✓ gerechnet. Ohne
    passende Zusatzarbeit in den Stammdaten oder wenn sie schon an der Position steht: nichts."""
    import re
    hw = str(m.get("hinweise") or "")
    if BIEGEN_HINWEIS not in hw:
        return p
    name = _biegen_name(katalog)
    if not name or name in {e["name"] for e in rechnen.zusatz_liste(p)}:
        return p
    treffer = re.search(BIEGEN_HINWEIS + r": (\d+) Biegung", hw)
    menge = int(treffer.group(1)) if treffer else 1
    try:
        d = json.loads(p.get("arbeitsgaenge") or "{}")
    except (TypeError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    liste = [e for e in d.get("erkannt") or () if isinstance(e, dict) and e.get("name")]
    if name not in {e["name"] for e in liste}:
        wort = f"Rohr abgewickelt: {menge} Biegung" + ("en" if menge != 1 else "")
        liste.append(dict(name=name, quelle="STEP", wort=wort, text=None, menge=menge))
        d["erkannt"] = liste
        p["arbeitsgaenge"] = json.dumps(d, ensure_ascii=False)
    return p


def _satz_stoesse(messwerte, satz_teile):
    """Stöße Rohrende an Rohrwand (STEP-JSON 1.18) je Satz ohne Häkchen „als Schweißbaugruppe“ für das Fenster
    „Satz in 3D“ (Alle Stöße stecken): {Satz: {stoesse: [...]}}; die Baugruppen tragen sie selbst (bg['stoesse'])."""
    from . import knickverbindung
    out = {}
    for datei in satz_teile:
        if any(m.get("datei") == datei and m.get("_baugruppe") for m in messwerte):
            continue
        kandidaten = knickverbindung.kandidaten_filtern(
            next((m.get("_nahtkandidaten") for m in messwerte if m.get("datei") == datei and m.get("_nahtkandidaten")),
                 None), messwerte, datei)
        stoesse = [k["stoss"] for k in kandidaten or () if isinstance(k, dict) and isinstance(k.get("stoss"), dict)]
        if stoesse:
            out[satzname(datei)] = dict(stoesse=stoesse)
    return out


def _ohne_naht(messwerte, datei, liste):
    """Teile der Datei ohne Nahtkandidat (STEP-JSON 1.20 "ohne_naht") als [{koerper, name}] für die Baugruppe; nur
    Körper, deren Position übernommen wird (liste = [(Position, Knoten)])."""
    nummern = {str(k) for m in messwerte if m.get("datei") == datei for k in m.get("_ohne_naht") or ()}
    if not nummern:
        return []
    artikel = {str(p.get("artikel") or "") for p, _ in liste}
    out = []
    for m in messwerte:
        k = str(m.get("koerper") or "")
        if m.get("datei") == datei and k in nummern and str(m.get("artikel") or "") in artikel:
            out.append(dict(koerper=k, name=str(m.get("artikel") or f"Körper {k}")))
    return out


def _knick_uebernehmen(p, m, messwerte, profil, form, mit_3d, regel, gewinde, maschine, zusatz_katalog, hinweise):
    """Leitteil einer Knickverbindung (Prüfdialog, knickverbindung.py): Konturen aller Schenkel auf dem gestreckten
    Rohr, V-Ausschnitte, Länge, Schneidweg und Enden aus dem Schneidweg-Rechner, gefaltetes Netz und Zusatzarbeit
    Knicken. Ergebnis: Messwerte für das Bohrbild (Bohrungen aller Schenkel)."""
    from . import knickrahmen, knickverbindung, schneidweg
    teile = m.get("_knick_teile") or []
    quelle = knickverbindung._quelle(messwerte, m)
    try:
        if m.get("_knick_v") is not None:      # gestreckt gezeichnet: gemessene V-Ausschnitte durch die des Rahmens
            eing = rechner_eingaben(m, form, profil.get("a"), profil.get("b"), mit_3d)
            eing["konturen"] = [z for z in eing.get("konturen") or () if not (
                z.get("art") == "Sonderkontur" and any(abs(_z(z, "x") - x) < 1.0 for x in m["_knick_v"]))]
            eing, r = knickrahmen.anwenden(eing, m["_knickrahmen"], profil)
            eing = schneidweg.v_ergaenzen(eing, profil)
        else:
            je_teil = {t["i"]: rechner_eingaben(quelle[t["i"]], form, profil.get("a"), profil.get("b"), mit_3d)
                       for t in teile}
            eing, r = knickverbindung.eingaben(m, je_teil, profil)
    except ValueError as f:
        hinweise.append(f"Knickverbindung nicht möglich: {f}")
        return m
    erg = schneidweg.rechnen(eing, profil, regel, gewinde, maschine)
    if erg["fehler"]:
        hinweise.append("Knickverbindung: " + " ".join(erg["fehler"]))
        return m
    p.update({n: w for n, w in erg["felder"].items() if n not in ("bohrungen", "gewinde_vorschlag")})
    p.update(laenge=erg["laenge"], technik=json.dumps(eing, ensure_ascii=False))
    netz = knickverbindung.netz_gefaltet(messwerte, m)
    if netz:
        p["_netz"] = mit_mutter(netz, m.get("_pfad"))
    zu, fehlt = knickrahmen.zusatz_eintragen(p.get("zusatz"), knickrahmen.anzahl(eing), zusatz_katalog or [],
                                             schneidweg.QUELLE_STEP)
    if zu:
        p["zusatz"] = zu
    if fehlt and zusatz_katalog is not None:
        hinweise.append(f"Zusatzarbeit '{knickrahmen.ZUSATZ_KNICKEN}' fehlt in den Stammdaten")
    herkunft = "einem Körper" if knickverbindung.ist_koerper(m) else \
        f"{len(teile)} Rohren ({', '.join(str(messwerte[t['i']].get('artikel')) for t in teile)})"
    hinweise.append(f"Knickrahmen aus {herkunft}: {knickrahmen.kurz(r)}" + ("; Stoß schweißen" if r["enden"] else ""))
    if not teile:
        return m
    return dict(m, **{n: knickverbindung.summe(messwerte, m, n) for n in ("bohrungen", "senkungen", "fliessloecher")})


def _nach_knoten_teilen(liste, struktur, neu, naechste, bericht):
    """Gleiche Teile in verschiedenen Unterbaugruppen der STEP-Struktur (z. B. Querrohr im Seitenrahmen und direkt im
    Gestell; Patrick 04.11.2026: „nicht alle Bauteile in Unterbaugruppen“): die Position wird je Unterbaugruppe
    geteilt (gleiche Artikelnummer, Stück je Satz = Körper dort, Netz mit den Lagen dieser Körper), damit
    baugruppe.aus_step jede in ihre Unterbaugruppe hängt statt alle direkt an die Baugruppe. Ändert liste und neu.
    Ergebnis: nächste freie Pos."""
    from .netz_daten import entpacken, packen
    knoten = [k for k in (struktur or {}).get("knoten") or () if isinstance(k, dict) and k.get("id")]
    wurzeln = [k["id"] for k in knoten if not k.get("eltern")]
    ids = {k["id"] for k in knoten} - set(wurzeln[:1] if len(wurzeln) == 1 else ())
    namen = {k["id"]: str(k.get("name") or k["id"]) for k in knoten}
    neu_liste = []
    for p, kn in liste:
        orte = [k if k in ids else "" for k in kn]
        gesamt = p.get("je_satz")
        if len(set(orte)) < 2 or not isinstance(gesamt, int) or gesamt != len(orte):
            neu_liste.append((p, kn))
            continue
        netz = entpacken(p.get("_netz")) if p.get("_netz") else None
        teile = []
        for ort in dict.fromkeys(orte):
            idx = [i for i, o in enumerate(orte) if o == ort]
            q = p if not teile else dict(p, pos=naechste)
            if teile:
                naechste += 10
            n = len(idx)
            q["je_satz"] = n
            if p.get("stueck"):
                q["stueck"] = p["stueck"] // gesamt * n
            if netz:
                z = dict(netz)
                for feld in ("lagen", "koerper"):
                    if isinstance(z.get(feld), list) and len(z[feld]) == len(orte):
                        z[feld] = [z[feld][i] for i in idx]
                if isinstance(z.get("lagen"), list) and len(z["lagen"]) < 2:
                    z.pop("lagen")
                q["_netz"] = packen(z)
            if q is not p:
                neu.insert(next(i for i, x in enumerate(neu) if x is teile[-1][0]) + 1, q)
            teile.append((q, [kn[i] for i in idx], ort))
        neu_liste += [(q, k) for q, k, _ in teile]
        bericht.append(f"{p.get('artikel')}: in {len(teile)} Unterbaugruppen, je Unterbaugruppe eine Position: "
                       + ", ".join(f"Pos. {q['pos']} {namen.get(o, 'Baugruppe') if o else 'Baugruppe selbst'} "
                                   f"({q['je_satz']} Stück)" for q, _, o in teile))
    liste[:] = neu_liste
    return naechste


def _baugruppen_anlegen(messwerte, satz_teile, neu, bericht, naechste, stueck=None):
    """Sätze aus Dateien mit Häkchen „als Schweißbaugruppe“ im Prüfdialog (_baugruppe): Position der Art
    Schweißbaugruppe mit den Unterbaugruppen der STEP-Struktur (baugruppe.aus_step), Teile zugeordnet. Ergebnis:
    nächste freie Pos."""
    from . import baugruppe, knickverbindung
    from .angebot import BAUGRUPPE

    def wert(datei, n):
        return next((m.get(n) for m in messwerte if m.get("datei") == datei and m.get(n)), None)
    bg_dateien = {d for d in satz_teile if wert(d, "_baugruppe")}
    # P8: Dateien „in Baugruppe …“ werden Unterbaugruppen einer anderen Schweißbaugruppe dieses Imports
    ziel_von = {d: wert(d, "_in_baugruppe") for d in bg_dateien if wert(d, "_in_baugruppe") in bg_dateien}
    for d, z in [(d, z) for d, z in ziel_von.items() if z in ziel_von or z == d]:     # nur eine Ebene
        bericht.append(f"Schweißbaugruppe {satzname(d)}: nicht in {satzname(z)} eingehängt, weil {satzname(z)} selbst "
                       "Unterbaugruppe ist; eigene Schweißbaugruppe angelegt")
    ziel_von = {d: z for d, z in ziel_von.items() if z not in ziel_von and z != d}
    for datei, liste in satz_teile.items():
        if datei not in bg_dateien or datei in ziel_von:
            continue
        name = satzname(datei)
        struktur = wert(datei, "_struktur")
        naechste = _nach_knoten_teilen(liste, struktur, neu, naechste, bericht)
        for d in [d for d in satz_teile if ziel_von.get(d) == datei]:
            naechste = _nach_knoten_teilen(satz_teile[d], wert(d, "_struktur"), neu, naechste, bericht)
        kandidaten = knickverbindung.kandidaten_filtern(wert(datei, "_nahtkandidaten"), messwerte, datei)
        unter = [dict(name=satzname(d), menge=wert(d, "_saetze") or 1, struktur=wert(d, "_struktur"),
                      teile=satz_teile[d], kandidaten=knickverbindung.kandidaten_filtern(
                          wert(d, "_nahtkandidaten"), messwerte, d))
                 for d in satz_teile if ziel_von.get(d) == datei]
        if unter:
            struktur, liste, kandidaten = baugruppe.unter_einhaengen(struktur, liste, kandidaten, unter)
            bericht.append(f"Schweißbaugruppe {name}: " + ", ".join(f"{u['name']} ({u['menge']} Stück)" for u in unter)
                           + " als Unterbaugruppe eingehängt")
        bg, hinweise = baugruppe.aus_step(name, struktur, liste, kandidaten)
        lose = _ohne_naht(messwerte, datei, liste) if not unter else []
        if lose:
            bg["ohne_naht"] = lose
        # Stöße Rohrende an Rohrwand (STEP-JSON 1.18) für „Alle Stöße stecken“; Körpernummern gelten je Datei, darum
        # nur ohne eingehängte Unterbaugruppen aus anderen Dateien
        stoesse = [k["stoss"] for k in kandidaten or () if isinstance(k, dict) and isinstance(k.get("stoss"), dict)]
        if stoesse and not unter:
            bg["stoesse"] = stoesse
        anzahl = wert(datei, "_saetze") or stueck or 1
        # Importstand merken: Editor „Zurücksetzen → wie aus STEP“ (Patrick 03.11.2026)
        bg[baugruppe.URSPRUNG] = dict(baugruppe.import_stand(bg, [q for q, _ in liste]), kopf=dict(bezeichnung=name, anzahl=anzahl))
        neu.append(dict(pos=naechste, art=BAUGRUPPE, bezeichnung=name, stueck=anzahl, satz=name, je_satz=1,
                        baugruppe=baugruppe.speichern(bg)))
        bericht.append(f"Schweißbaugruppe {name}: Pos. {naechste}, {len(liste)} Einzelteil-Positionen, "
                       f"{len(bg['knoten'])} Unterbaugruppen" + ("" if struktur else " (Datei ohne Struktur)")
                       + (f", {sum(len(v['teile']) for v in bg['vorschlaege'])} Nahtkandidaten als Vorschlag" if
                          bg["vorschlaege"] else "") + "; Nahtgruppen und Arbeitsgänge im Editor ergänzen")
        spalte = [v for v in bg["vorschlaege"] if baugruppe._zahl(v.get("spalt"))]
        if spalte:
            bericht.append(f"Schweißbaugruppe {name}: {len(spalte)} Nahtvorschl{'ag' if len(spalte) == 1 else 'äge'} "
                           f"mit Spalt (bis {baugruppe._text(max(v['spalt'] for v in spalte))} mm), prüfen")
        if lose:
            bericht.append(f"Schweißbaugruppe {name}: ohne Naht zu einem anderen Teil: "
                           + ", ".join(x["name"] for x in lose) + " – lose? prüfen")
        bericht += [f"{p.get('artikel')}: {h}" for (p, _), h in zip(liste, hinweise) if h]
        naechste += 10
    return naechste
