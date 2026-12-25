"""Geometrieauswertung von Rohrlaserteilen aus STEP-Dateien (OpenCascade).

Je Volumenkörper wird ermittelt:
- Rohrachse, Teilelänge (Ausdehnung entlang der Achse)
- Profilform, Abmessungen, Wandstärke, Querschnittsfläche
- Schneidweg getrennt nach Anfangsschnitt (Ende A), Endschnitt (Ende B) und
  Innenkonturen; Gravuren (nicht durchgehend) separat
- Anzahl Konturen (= Einstiche, ohne Gravur), Rundbohrungen je Durchmesser
- Innenkonturen je Kontur mit Größe (Hüllmaß der abgewickelten Kontur, Bohrung Ø) für die Einteilung
  klein/mittel/groß
- auf Wunsch (netz=True) ein Dreiecksnetz für die 3D-Ansicht im Programm: Flächen und Schnittkonturen nach Art
  (Außenwand, Innenwand, Anfangsschnitt, Endschnitt, Innenkontur, Gravur), Rohrachse = Z ab 0

Lokales Rohrkoordinatensystem (_lage): Z = Rohrachse, Ursprung auf der Schwerlinie des Querschnitts, X = Breite
(längere Seite des kleinsten umschreibenden Rechtecks), Y = Höhe. Die Achse kommt aus den Flächennormalen eines
groben Netzes, damit sie auch bei Freiformflächen (B-Spline) und beliebiger Lage im Raum stimmt.

Annahmen:
- Gerades Rohr mit konstantem Querschnitt (gebogene Rundrohre: step_biegerohr, vor dieser Messung).
- Schnitt- und Merkmalsflächen sind zusammen kleiner als der Außenmantel; sonst gilt die Erkennung als unsicher
  und es werden keine Maße ausgegeben.
- Jede Fläche, die nicht zur Außen- oder Innenwand gehört, gehört zu einem
  Merkmal. Reicht das Merkmal bis zur Innenwand, ist es ein Schnitt
  (Enden, Bohrungen, Ausschnitte), sonst eine Gravur.
- Der Schneidweg wird auf der Außenhaut gemessen. Beide Endschnitte zählen
  voll je Teil (kein gemeinsamer Trennschnitt).
- Offene Profile (U, C, L, Flachstahl): eine Kontur im Querschnitt; Schnittlänge = halbe Länge der Konturkanten
  (der Laser schneidet jede Wand einmal), siehe _offen_konturen.
"""
import math
import os
import re
import time
from dataclasses import dataclass, field

from OCP.STEPControl import STEPControl_Reader
from OCP.IFSelect import IFSelect_RetDone
from OCP.TopAbs import TopAbs_SOLID, TopAbs_FACE, TopAbs_EDGE, TopAbs_VERTEX, TopAbs_WIRE
from OCP.TopExp import TopExp, TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.BRepBndLib import BRepBndLib
from OCP.Bnd import Bnd_Box
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_Transform
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.GCPnts import GCPnts_AbscissaPoint
from OCP.GeomAbs import GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_Cone, GeomAbs_Torus, GeomAbs_Line, GeomAbs_BSplineSurface, GeomAbs_BezierSurface, GeomAbs_SurfaceOfRevolution
from OCP.ShapeAnalysis import ShapeAnalysis_FreeBounds
try:  # OCP >= 7.8
    from OCP.collections import (IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher as TopTools_IndexedMapOfShape,
                                 IndexedDataMap_TopoDS_Shape_List_TopoDS_Shape_TopTools_ShapeMapHasher
                                 as TopTools_IndexedDataMapOfShapeListOfShape,
                                 HSequence_TopoDS_Shape as TopTools_HSequenceOfShape)
except ImportError:  # ältere OCP-Versionen
    from OCP.TopTools import (TopTools_IndexedMapOfShape, TopTools_IndexedDataMapOfShapeListOfShape,
                              TopTools_HSequenceOfShape)
from OCP.BRep import BRep_Tool
from OCP.gp import gp_Pln, gp_Pnt, gp_Dir, gp_Vec, gp_Ax2, gp_Ax3, gp_Trsf
from OCP.TopLoc import TopLoc_Location

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))     # programm/: Normtabellen aus rohrlaser
from rohrlaser import dreid, normprofile, rp_profile  # noqa: E402

# ISO-Regelgewinde: Kernlochbohrung nach DIN 336 (Vorgabe; im Programm gelten die Stammdaten 'Gewinde')
KERNLOCH = [("M3", 2.5), ("M4", 3.3), ("M5", 4.2), ("M6", 5.0), ("M8", 6.8), ("M10", 8.5),
            ("M12", 10.2), ("M14", 12.0), ("M16", 14.0), ("M20", 17.5)]

TOL_WAND = 0.05     # mm, Abstand eines Punkts zur Profilkontur
TOL_PARALLEL = 1e-3
SCHRAEG_3D = 0.5     # Grad: ab dieser Neigung gegen die Wandnormale bekommt eine Bohrung neigung_l/neigung_q (3D)
BOHRUNG_UMFANG_MAX = 1.6   # Rand einer „Bohrung“ höchstens 1,6 · π · Ø / cos(Neigung), sonst Sonderkontur (Katalog G4)
BOHRUNG_SCHRAEG_MAX = 80.0  # Grad: liegt die Zylinderachse fast in der Wandebene, ist es keine Bohrung (G4)


@dataclass
class Teil:
    datei: str
    koerper: int
    profilform: str = ""
    abm_a: float = 0.0          # Ø bzw. Breite
    abm_b: float = 0.0          # Höhe (0 bei Rundrohr)
    wandstaerke: float = 0.0
    flaeche: float = 0.0        # Querschnitt mm²
    laenge: float = 0.0
    schneidweg: float = 0.0
    konturen: int = 0
    ende_a: float = 0.0         # Schnittlänge Ende A (Anfang, kleineres Achsmaß) [mm]
    ende_a_gerade: bool = False # Ende A ist ein gerader Schnitt (senkrecht zur Achse)
    ende_b: float = 0.0
    ende_a_huelle: float = 0.0  # Hüllmaß des Anfangs-/Endschnitts für die Konturklasse (_ende_huellmass) [mm]
    ende_b_huelle: float = 0.0
    ende_b_gerade: bool = False
    innen: float = 0.0          # Schneidweg aller Innenkonturen (Bohrungen, Ausschnitte)
    innen_konturen: int = 0
    gravur: float = 0.0         # Konturlänge nicht durchgehender Merkmale (Gravur/Markierung)
    gravur_konturen: int = 0
    bohrungen: dict = field(default_factory=dict)  # Ø -> Anzahl (durchgehende Rundbohrungen)
    senkungen: dict = field(default_factory=dict)  # (Bohrungs-Ø, Senk-Ø) -> Anzahl (Senkbohrungen)
    fliessloecher: dict = field(default_factory=dict)  # Kernloch-Ø -> Anzahl (Fließlochbohrungen mit Kragen)
    # dargestellte Gewinde der Bohrungen (gewinde_zuordnen, Gewindeerkennung G3 18.12.2026): je Bohrungs-Ø und Nenn-Ø
    # dict(d, nenn, laenge, anzahl, quelle); leer = keine
    gewinde_merkmale: list = field(default_factory=list)
    innen_liste: list = field(default_factory=list)  # je Innenkontur (Größe = größtes Hüllmaß, Länge) [mm]
    hinweise: list = field(default_factory=list)
    innen_a: float = 0.0        # Innenmaß Ø bzw. Breite (Hohlprofile)
    innen_b: float = 0.0        # Innenmaß Höhe
    wand_messungen: list = field(default_factory=list)  # je Messstelle (z ab Ende A, x, y, Wert, Seite) [mm]
    sicherheit: dict = field(default_factory=dict)       # je Merkmal: sicher / wahrscheinlich / unsicher / …
    bilanz: dict = field(default_factory=dict)  # Schneidweg-Bilanz (_schneidweg_bilanz), nur Prüfung, {} = nicht gerechnet
    achse_global: tuple = ()    # Richtung der Rohrachse (Ende A -> B) in der Datei, Einheitsvektor
    ende_a_global: tuple = ()   # Mitte von Ende A (Schwerlinie, z = 0) in der Datei [mm]
    x_global: tuple = ()        # lokale X-Richtung (Breite) in der Datei: mit Achse und Ende A die Einbaulage
    bezug: float = 0.0          # 0°-Richtung des Umfangswinkels im Messsystem (_bezug), für nach_bezug_drehen
    konturen_liste: list = field(default_factory=list)  # je Kontur ein dict: Art, Lage (z, Winkel, Seite), Maße
    # Import (je Datei bzw. je Körper)
    einheit: str = ""           # Längeneinheit laut Datei (mm, cm, m, inch, ft); gemessen wird immer in mm
    meldungen: list = field(default_factory=list)  # Meldungen des STEP-Lesers zur Datei
    bauteil: str = ""           # Name des Bauteils in der STEP-Datei (Produktname), leer = keiner
    pfad: str = ""              # Lage in der Baugruppe: "Gestell/Rahmenseite[2]/Strebe" (Instanznummer ab 2)
    knoten: str = ""            # Knoten der Baugruppenstruktur, in dem das Bauteil steckt (struktur["knoten"])
    struktur: dict = None       # Baugruppenstruktur der Datei (je Datei gleich), siehe _struktur
    naehte: list = None         # Nahtkandidaten der Datei (je Datei gleich), siehe _nahtkandidaten
    ohne_naht: list = None      # Körper der Datei ohne Nahtkandidat (nur am ersten Teil), siehe _ohne_naht
    koerperart: str = ""        # Volumenkörper / aus Flächenmodell genäht / Flächenmodell offen
    gueltig: bool = None        # Geometrieprüfung (OpenCascade) bestanden; None = nicht geprüft
    volumen: float = 0.0        # mm³
    oberflaeche: float = 0.0    # mm²
    n_flaechen: int = 0
    n_kanten: int = 0
    huelle: tuple = ()          # Hüllquader in Dateilage (dx, dy, dz) [mm]
    kennung: str = ""           # Fingerabdruck v2, lage- und drehunabhängig (kennung_v2; A-2026-007 P4), "" = keiner
    netz: dict = None           # 3D-Ansicht: {p: [x, y, z, …], t: {Art: [i, j, k, …]}, l: {Art: [[x, y, z, …], …]}}
    bauteiltyp: str = ""        # Profil, Blech oder Blech gekantet ("" = nicht erkannt)
    stegdicke: float = 0.0      # I-/H-Träger, T-Profil (Wandstärke = Stegdicke)
    flanschdicke: float = 0.0   # I-/H-Träger (Mittel beider Flansche), T-Profil
    symmetrisch: bool = None    # Träger: Steg mittig, Flansche gleich
    radius: float = 0.0         # Träger: Ausrundung Steg/Flansch (aus der Fläche, ca.)
    normprofil: str = ""        # zugeordnetes Normprofil (IPE 200, HEB 160, UPN 100, L 50x50x5, T 50) oder leer
    blech: dict = None          # nur Bleche: Länge, Breite, Dicke, Flächen, Kontur, Bohrungen, Fingerabdruck (_blech_daten)
    # Grenzfälle Flachstahl/Blech und Profil/Kantteil: dasselbe Teil in der anderen Art gemessen (ohne Netz), im
    # Prüfdialog wählbar; ersatz = nicht so messbar, Werte aus der ersten Messung abgeleitet
    alternative: object = None
    ersatz: bool = False
    # Anbauteile (aufgeschweißte Bolzen, Laschen, Bleche, Muttern, Kopfplatten): nicht Teil der Rohrlaser-Geometrie,
    # je Teil Art, Lage, Aufstandsfläche und Gravur (_anbau_beschreiben); trennung: Regelanteil, Vertrauen und die
    # Messung ohne Trennung (Kurzfassung) – leer, wenn nichts abgetrennt wurde
    anbauteile: list = field(default_factory=list)
    trennung: dict = None
    gravur_anbau: float = 0.0   # Gravur an den Anbauteilen [mm], in gravur enthalten
    # Hohlprofile: Zahl der Innenkonturen (Kammern) und Länge aller Konturen des Querschnitts (Fingerabdruck RP-Profile)
    kammern: int = 0
    kontur_umfang: float = 0.0
    verbund: str = ""           # Verbundprofil: Kern (Kunststoff o. ä.) in der Kammer eines anderen Körpers
    biegerohr: dict = None      # Biegerohr (step_biegerohr): Mittellinie, Elemente, LRA, XYZ; sonst None
    knick_schenkel: list = None  # Knickrahmen aus einem Körper (step_knickrahmen): gemessene Rohrstücke; sonst None
    # Zentrale Art-Entscheidung (step_arten, Patrick 04.11.2026): die übrigen Arten (Blech, Rohr/Profil, Dreh-/Frästeil)
    # außer alternative als {Gruppe: Teil}, nicht messbare Arten mit Grund, Grund und Regel der gewählten Art
    arten: dict = None
    arten_grund: dict = None
    art_grund: str = ""
    art_regel: str = ""
    offene_seite: dict = None   # offenes Rohr geschlossen (step_offenes_rohr): Seite, Lücken, Länge; sonst None
    geschlossen: object = None  # offen gezeichnetes Rohr: Messung mit ergänzter Wand (Teil); sonst None
    drehfraes: dict = None      # Dreh- oder Frästeil (step_drehfraes): Art, Maße, Merkmale, Fingerabdruck; sonst None
    # Geometrieprüfung des Körpers wie gelesen (step_qualitaet.koerper_pruefen, Master-Auftrag 24.11.2026): Status,
    # Toleranzen, offene Kanten, Fehlerarten, Reparatur-Probe, CAD-Prüfwerte, doppelte Körper; Datei-Kennzahlen
    qualitaet: dict = None
    pruefung_datei: dict = None
    # Kantenkatalog (step_kantenkatalog, NexTube-Recherche 30.11.2026, K1): Zusammenfassung je Rohr, im Prüfprotokoll
    # unter "kantenkatalog"; None = nicht gerechnet (kein Rohr)
    kanten: dict = None

    @property
    def pruefstatus(self):
        """'nicht messbar' (kein Profil erkannt), 'prüfen' (unsichere Merkmale, Hinweise, ungültige Geometrie) oder
        'plausibel'. Plausibel heißt nur: die Messung ist in sich stimmig – keine Fertigungsfreigabe."""
        if not self.profilform or self.laenge <= 0:
            return "nicht messbar"
        # Fase am Ende: nur Hinweis, Annahme längste Länge gilt (Patrick 22.10.2026), daher kein „prüfen“
        # Meldung des STEP-Lesers zur Datei (z. B. ein Kopfeintrag, den der Leser nicht kennt) steht bei jedem Körper:
        # ist die Geometrie des Körpers gültig, bleibt sie ein Hinweis (Messreihe 10.11.2026: Power Rack, 55 Körper
        # nur deshalb „prüfen“)
        # Rohr mit angeschweißtem Blech (L1): als Rohr mit Anbauteil stimmig, gelb macht erst die Ampel im Programm
        if any(FASE_HINWEIS not in h and "Rohr mit angeschweißtem Blech" not in h
               and not (h.startswith(LESER_HINWEIS) and self.gueltig is not False)
               for h in self.hinweise) or self.gueltig is False or "unsicher" in self.sicherheit.values() or \
                "Sonderprofil" in self.profilform:
            return "prüfen"
        return "plausibel"

    @property
    def profil_id_vorschlag(self):
        f = lambda x: (f"{x:.1f}".rstrip("0").rstrip(".")).replace(".", ",")
        if self.profilform == "Rundrohr":
            return f"RR {f(self.abm_a)}x{f(self.wandstaerke)}"
        if self.profilform == "Quadratrohr":
            return f"QR {f(self.abm_a)}x{f(self.abm_a)}x{f(self.wandstaerke)}"
        if self.profilform == "Rechteckrohr":
            return f"RE {f(self.abm_a)}x{f(self.abm_b)}x{f(self.wandstaerke)}"
        oval = {"Flachoval": "FO", "Halbflachoval": "HFO", "Elliptisch": "EL"}.get(self.profilform)
        if oval:        # Ovalrohre (Importengine 20.11.2026): Kürzel wie profil_neu/optimierung.PROFILFORM
            return f"{oval} {f(self.abm_a)}x{f(self.abm_b)}x{f(self.wandstaerke)}"
        if self.normprofil and (self.profilform in ("U-Profil", rp_profile.FORM) + TRAEGER
                                or self.normprofil.startswith(("Kant-", "U-Stahl", normprofile.HALFEN_NAME))):
            return self.normprofil
        if self.profilform == "I-/H-Träger":
            return f"I {f(self.abm_a)}x{f(self.abm_b)}x{f(self.stegdicke)}x{f(self.flanschdicke)}"
        if self.profilform == "T-Profil":
            return f"T {f(self.abm_a)}x{f(self.abm_b)}x{f(self.stegdicke)}x{f(self.flanschdicke)}"
        kurz = {"U-Profil": "U", "C-Profil": "C", "L-Profil": "L"}.get(self.profilform)
        if kurz:
            return f"{kurz} {f(self.abm_a)}x{f(self.abm_b)}x{f(self.wandstaerke)}"
        if self.profilform == "Vieleckrohr" and getattr(self, "_vieleck", None):
            # Q2 (E-4): 'PG6 40x2' = Seitenzahl, Schlüsselweite x Wand (rohrlaser/vieleckprofile.py)
            return f"PG{self._vieleck[0]} {f(self._vieleck[1])}x{f(self.wandstaerke)}"
        if self.profilform == "Flachstahl":
            return f"FL {f(self.abm_a)}x{f(self.abm_b)}"
        if self.profilform == "Vierkantstahl":
            return f"VK {f(self.abm_a)}"
        if self.profilform == "Rundstahl":
            return f"RD {f(self.abm_a)}"
        return ""


EINHEITEN = {".MILLI.": "mm", ".CENTI.": "cm", ".DECI.": "dm", ".KILO.": "km", "$": "m"}


def _einheit(pfad):
    """Längeneinheit laut STEP-Datei (nur zur Information: OpenCascade rechnet beim Lesen in mm um)."""
    import re
    try:
        text = open(pfad, encoding="latin-1", errors="replace").read()
    except OSError:
        return ""
    text = re.sub(r"\s+", "", text.upper())
    m = re.search(r"CONVERSION_BASED_UNIT\('([^']*)'[^;]*LENGTH_UNIT", text) or \
        re.search(r"LENGTH_UNIT\(\)[^;]*CONVERSION_BASED_UNIT\('([^']*)'", text)
    if m:
        return {"INCH": "inch", "FOOT": "ft"}.get(m.group(1), m.group(1).lower())
    m = re.search(r"LENGTH_UNIT\(\)NAMED_UNIT\(\*\)SI_UNIT\(([^,]*),\.METRE\.\)", text) or \
        re.search(r"SI_UNIT\(([^,]*),\.METRE\.\)[^;]*LENGTH_UNIT", text)
    return EINHEITEN.get(m.group(1), m.group(1)) if m else "unbekannt"


def _konsole_mitschneiden(fn):
    """Führt fn aus und gibt (Ergebnis, Konsolenausgabe) zurück. OpenCascade schreibt Lesefehler direkt auf die
    Konsole (Dateideskriptor 1), nicht über Python."""
    import os
    import re
    import tempfile
    sys_out = None
    try:
        import sys
        sys.stdout.flush()
        sys_out = os.dup(1)
    except (OSError, ValueError):
        return fn(), ""
    with tempfile.TemporaryFile(mode="w+b") as tmp:
        os.dup2(tmp.fileno(), 1)
        try:
            erg = fn()
        finally:
            os.dup2(sys_out, 1)
            os.close(sys_out)
        tmp.seek(0)
        text = tmp.read().decode("utf-8", "replace")
    return erg, re.sub(r"\x1b\[[0-9;]*m", "", text)


from step_heilung import GROSS_AB_MB, SCHNELL_OHNE, form_gueltig, heilgrenze_einstellen, schnell_einstellen, schnell_tabelle  # noqa: E402,F401,E501
from step_kantenkatalog import kurvenlaenge  # noqa: E402  (AA-01: eine Längenfunktion für alle Kanten)


def _grosse_datei_einstellen(leser, pfad):
    """leser: Reader oder Liste (STEPCAFControl und STEPControl); True, wenn die zwei Prüfungen aus sind. NACH ReadFile
    aufrufen: vorher gesetzte Werte setzt ReadFile zurück (C-2026-002 B1-1, Paket 1b: vollständige Tabelle)."""
    return schnell_einstellen(leser, pfad)


# Prüfprofil des Lesers (C-2026-002 Paket 1, Prüftransparenz): was beim Einlesen tatsächlich an Heilung lief, aus dem
# Leser zurückgelesen (nicht aus der Absicht). Ändert nichts am Lesen.
PROFIL_PARAMETER = ("FixShape.Tolerance3d", "FixShape.MaxTolerance3d", "FixShape.MinTolerance3d")


def leseprofil(r, pfad, leser, rueckfall=False):
    """Prüfprofil des STEP-Lesers r nach der Übertragung: dict(leser, rueckfall, dateigroesse_mb, shapefix
    'vollständig' | 'beschleunigt' | 'unbekannt', ausgelassen [Schalter auf 0], grund, parameter {Name: Wert}).
    Nie eine Ausnahme."""
    out = dict(leser=leser, rueckfall=bool(rueckfall), dateigroesse_mb=None, shapefix="unbekannt", ausgelassen=[],
               grund="", parameter={})
    try:
        out["dateigroesse_mb"] = round(_Path(pfad).stat().st_size / 1e6, 2)
    except OSError:
        pass
    try:
        from OCP.TCollection import TCollection_AsciiString
        werte = r.GetShapeFixParameters()
        if werte.Extent():
            aus = []
            for name in SCHNELL_OHNE:
                k = TCollection_AsciiString(name)
                if werte.IsBound(k) and werte.Find(k).ToCString().strip() == "0":
                    aus.append(name)
            for name in PROFIL_PARAMETER:
                k = TCollection_AsciiString(name)
                if werte.IsBound(k):
                    out["parameter"][name] = werte.Find(k).ToCString().strip()
            out["ausgelassen"] = aus
            out["shapefix"] = "beschleunigt" if aus else "vollständig"
            if aus:
                out["grund"] = f"Datei ab {GROSS_AB_MB} MB: Einlesen ohne Prüfung sich kreuzender Kanten"
    except Exception as e:  # noqa: BLE001 – Profil ist Zusatz: Grund im Profil statt still
        out["grund"] = f"Heilung nicht zurücklesbar ({type(e).__name__})"
    return out


_ENDUNG_ART = {".step": "STEP", ".stp": "STEP", ".igs": "IGES", ".iges": "IGES", ".tubx": "TUBX", ".lst": "LST",
               ".bpf": "BPF", ".artube": "ARTUBE"}


def leser_art(pfad):
    """Welcher Leser die Datei liest: am Inhalt erkannt (rohrlaser.dateiformat, Importengine 2.0: „Dateiendungen
    allein reichen nicht“), die Endung zählt nur, wenn der Inhalt nichts Messbares verrät (dann wie bisher). So liest
    eine IGES-Datei mit Endung .stp der IGES-Leser, eine STEP-Datei mit Endung .txt der STEP-Leser. Eine TRUMPF-LST
    ohne Schneidweg (Fertigungsauftrag) und Herstellerformate unter falscher Endung ergeben eine klare Meldung."""
    endung = _ENDUNG_ART.get(_Path(str(pfad)).suffix.lower())
    try:
        from rohrlaser import dateiformat
        f = dateiformat.erkennen(pfad)
    except Exception:       # noqa: BLE001 – Erkennen ist Zusatz: dann wie bisher nach der Endung
        return endung or "STEP"
    if f.art == dateiformat.LST_AUFTRAG:
        raise ValueError("TRUMPF-Fertigungsauftrag ohne Schneidweg (nur Programmnamen und Stückzahlen): bitte die "
                         "LST der Programme selbst importieren")
    if f.messbar:
        return f.art
    if f.art in (dateiformat.OLE, dateiformat.CATIA, dateiformat.PARASOLID, dateiformat.MEGACAD, dateiformat.STL,
                 dateiformat.ACIS):
        raise ValueError(f"{f.name} unter der Endung {f.endung or '(ohne)'}: kein lesbares CAD-Format, bitte als "
                         "STEP speichern")
    return endung or "STEP"


def lies_step_info(pfad, _voll=False, _ersatz=None):
    """Liest eine STEP-Datei. Ergebnis: (Körper, Info). Körper = Liste (Art, Shape) mit Art 'Volumenkörper',
    'aus Flächenmodell genäht' (geschlossene Fläche zu Volumen gemacht) oder 'Flächenmodell offen' (nicht messbar).
    Info: einheit, meldungen (Fehler/Warnungen des Lesers), baugruppe (mehrere Körper). Nichts wird still verworfen:
    alles, was weder Volumenkörper noch nähbar ist, kommt als 'Flächenmodell offen' zurück.
    Wirft ValueError, wenn die Datei nicht lesbar ist. IGES-Dateien (.igs/.iges) liest lies_iges_info."""
    art = leser_art(pfad)
    if art == "IGES":
        return lies_iges_info(pfad)
    if art == "TUBX":       # TRUMPF TubeCAM (Patrick 20.11.2026): Netz wie STEP messen
        from step_tubx import lies_tubx_info
        return lies_tubx_info(pfad)
    if art == "LST":        # TRUMPF-LST (Patrick 24.11.2026): aus dem Schneidweg
        from step_lst import lies_lst_info
        return lies_lst_info(pfad)
    if art in ("BPF", "ARTUBE"):    # BLM ArTube/BPF (Patrick 24.11.2026) wie STEP
        from step_blm import lies_blm_info
        return lies_blm_info(pfad)
    if _ersatz is None:     # Algorithmus 3.0: Gewindestangen mit Freiform-Gewinde ohne Heilung als Zylinder
        import step_normersatz
        (kopie, liste), _ = _konsole_mitschneiden(lambda: step_normersatz.ersetzen(pfad))
        _ersatz = (kopie, liste) if kopie else ()
    try:
        return _lies_step(pfad, _voll, _ersatz)
    finally:
        if _ersatz and not _voll:
            try:
                os.unlink(_ersatz[0])
            except OSError:
                pass


def _lies_step(pfad, _voll, _ersatz):
    """lies_step_info für STEP; _ersatz = (Kopie mit Ersatzzylindern, Liste) aus step_normersatz.ersetzen oder ()."""
    from OCP.IFSelect import IFSelect_RetVoid
    lesen = _ersatz[0] if _ersatz else pfad
    try:            # mit Baugruppenstruktur und Namen (XCAF); Körper in derselben Reihenfolge wie ohne
        from OCP.STEPCAFControl import STEPCAFControl_Reader
        caf = STEPCAFControl_Reader()
        caf.SetNameMode(True)
        r = caf.ChangeReader()
    except ImportError:
        caf, r = None, STEPControl_Reader()
    uhr = time.monotonic()
    status, ausgabe = _konsole_mitschneiden(lambda: r.ReadFile(str(lesen)))
    schnell = not _voll and _grosse_datei_einstellen([x for x in (caf, r) if x is not None], pfad)  # nach ReadFile
    heilgrenze_einstellen([x for x in (caf, r) if x is not None])     # nur Messwerkzeug (RL_HEILUNG_MAX_MM, E-2)
    phasen = dict(lesen_s=time.monotonic() - uhr)       # Dauer je Schritt (Tempo-Protokoll, Master-Auftrag 21.11.)
    fehler = [z.strip(" *") for z in ausgabe.splitlines() if "ERR" in z or "Fail" in z]
    if status != IFSelect_RetDone:
        grund = "leer oder kein STEP" if status == IFSelect_RetVoid else "Syntaxfehler"
        raise ValueError(f"STEP-Datei nicht lesbar ({grund})" + (": " + "; ".join(fehler[:3]) if fehler else ""))
    meldungen = list(fehler)
    chk = r.WS().ModelCheckList(False)
    chk.Start()
    while chk.More():
        c = chk.Value()
        meldungen += [f"Fehler: {c.CFail(i)}" for i in range(1, c.NbFails() + 1)]
        meldungen += [f"Warnung: {c.CWarning(i)}" for i in range(1, c.NbWarnings() + 1)]
        chk.Next()
    doc = None
    uhr = time.monotonic()
    if caf is not None:
        try:
            doc = _caf_uebertragen(caf)
        except Exception:  # Struktur und Namen sind Zusatz: ohne sie wie bisher messen
            doc = None
    rueckfall = False
    if doc is None:
        if caf is not None:         # Übertragung abgebrochen: neu lesen ohne Struktur
            r = STEPControl_Reader()
            r.ReadFile(str(lesen))
            schnell = not _voll and _grosse_datei_einstellen(r, pfad)       # Rückfall wie der Hauptweg (B1-4)
            heilgrenze_einstellen(r)
            rueckfall = True
        r.TransferRoots()
    shape = r.OneShape()
    if schnell and not form_gueltig(shape):
        # C-2026-002 Paket 1b, Variante c: ohne die zwei Prüfungen ungültig (z. B. sich kreuzende Kontur) – dann mit
        # voller Heilung neu lesen, damit die Messung dieselbe Form sieht wie bisher
        koerper, info = lies_step_info(pfad, _voll=True, _ersatz=_ersatz)
        info["pruefprofil"]["nachgelesen"] = True
        info["pruefprofil"]["grund"] = "schnell gelesen ungültig: mit voller Heilung neu gelesen"
        info["phasen"]["schnell_verworfen_s"] = time.monotonic() - uhr
        return koerper, info
    phasen["uebertragen_s"] = time.monotonic() - uhr    # in Körper umwandeln und dabei heilen (ShapeFix)
    koerper = [("Volumenkörper", TopoDS.Solid(x)) for x in _liste(shape, TopAbs_SOLID)]
    # Flächen außerhalb von Volumenkörpern (Flächenmodelle): zusammennähen, geschlossene Schalen werden Volumen
    lose = []
    ex = TopExp_Explorer(shape, TopAbs_FACE, TopAbs_SOLID)
    while ex.More():
        lose.append(ex.Current())
        ex.Next()
    if lose:
        uhr = time.monotonic()
        naehen = {}
        koerper += _naehen(lose, protokoll=naehen)
        phasen["naehen_s"] = time.monotonic() - uhr
    else:
        naehen = None
    meldungen = list(dict.fromkeys(m for m in meldungen if m and not leser_harmlos(m)))
    fehlt = _fehlende_koerper(r, koerper)
    if fehlt:
        meldungen.insert(0, fehlt)
    info = dict(einheit=_einheit(pfad), meldungen=meldungen[:20], baugruppe=len(koerper) > 1, struktur=None,
                bauteile={})
    if doc is not None:
        uhr = time.monotonic()
        try:
            info["struktur"], info["bauteile"] = _struktur(doc, koerper, _Path(pfad).stem)
        except Exception:  # wie oben: Struktur darf die Messung nie verhindern
            pass
        phasen["struktur_s"] = time.monotonic() - uhr
        try:        # Gewindeerkennung G3: Bohrungen mit eigener Farbe
            markiert = _bohrungen_markiert(doc, koerper)
            if markiert:
                info["bohrungen_markiert"] = markiert
        except Exception as e_:  # noqa: BLE001 – Zusatz: nie das Lesen verhindern, Grund steht in der Info
            info["bohrungen_markiert_fehler"] = type(e_).__name__
    info["phasen"] = phasen
    info["pruefprofil"] = leseprofil(r, pfad, "STEPControl" if caf is None or rueckfall else "STEPCAFControl",
                                     rueckfall)
    info["heilung"] = _heilmeldungen(r)         # C-2026-002 Paket 2: Heilungsprotokoll (je Datei)
    info["naehen"] = naehen
    if _ersatz:
        info["normersatz"] = _ersatz[1]
    return koerper, info


def _fehlende_koerper(r, koerper):
    """Text, wenn die Datei mehr Volumenkörper enthält, als gelesen wurden (Rechenkern 2.0, Paket 4: in einer
    Baugruppe mit einem beschädigten Körper ließ der Leser ihn still weg, 47 statt 48 Teile ohne Hinweis), sonst "".
    Gezählt werden die Volumenkörper-Einträge (MANIFOLD_SOLID_BREP) im eingelesenen Modell; ein Eintrag, den die
    Baugruppe mehrfach einbaut, ergibt mehrere Körper – gemeldet wird also nur, wenn weniger Körper als Einträge da
    sind. Die Messwerte ändern sich dadurch nicht."""
    try:
        liste = r.WS().GiveList("xst-type(ManifoldSolidBrep)")
        n = liste.Length() if liste is not None else 0
    except Exception:  # Zählen ist Zusatz: ohne Zahl kein Hinweis
        return ""
    gelesen = sum(1 for art, _ in koerper if art == "Volumenkörper")
    if gelesen >= n:
        return ""
    fehlen = "er fehlt" if n - gelesen == 1 else "sie fehlen"
    return (f"{n - gelesen} von {n} Volumenkörpern der Datei nicht lesbar (beschädigt?) – {fehlen} in der Liste, "
            f"Datei prüfen oder neu exportieren")


IGES_ENDUNGEN = (".igs", ".iges")
CAD_ENDUNGEN = (".step", ".stp") + IGES_ENDUNGEN + (".tubx", ".bpf", ".artube", ".lst")  # step_tubx, step_blm, step_lst


def ist_iges(pfad):
    return _Path(str(pfad)).suffix.lower() in IGES_ENDUNGEN


def lies_iges_info(pfad):
    """IGES-Datei lesen (Patrick 05.11.2026 „Iges import einbauen“), Ergebnis wie lies_step_info. IGES kennt keine
    Baugruppe und keine Bauteilnamen; Flächenmodelle (der Normalfall) werden wie bei STEP genäht. Biegungen und
    Bohrungen stehen in IGES oft als Dreh- oder Freiformflächen: was genau einer Ebene, einem Zylinder, Kegel,
    Torus oder einer Kugel entspricht, wird vorher in diese Fläche umgewandelt (sonst kein Kantteil, kein Kreis)."""
    from OCP.IFSelect import IFSelect_RetVoid
    from OCP.IGESControl import IGESControl_Reader
    r = IGESControl_Reader()
    status, ausgabe = _konsole_mitschneiden(lambda: r.ReadFile(str(pfad)))
    fehler = [z.strip(" *") for z in ausgabe.splitlines() if "ERR" in z or "Fail" in z]
    if status != IFSelect_RetDone:
        grund = "leer oder kein IGES" if status == IFSelect_RetVoid else "Syntaxfehler"
        raise ValueError(f"IGES-Datei nicht lesbar ({grund})" + (": " + "; ".join(fehler[:3]) if fehler else ""))
    _konsole_mitschneiden(r.TransferRoots)
    shape = r.OneShape()
    if shape is None or shape.IsNull() or not _liste(shape, TopAbs_FACE):
        raise ValueError("IGES-Datei nicht lesbar (leer oder kein IGES)" + (": " + "; ".join(fehler[:3]) if fehler else ""))
    koerper = [("Volumenkörper", _solid_analytisch(TopoDS.Solid(x))) for x in _liste(shape, TopAbs_SOLID)]
    roh = []
    ex = TopExp_Explorer(shape, TopAbs_FACE, TopAbs_SOLID)
    while ex.More():
        roh.append(TopoDS.Face(ex.Current()))
        ex.Next()
    for gruppe in _iges_ebenen(r, roh):
        koerper += _naehen([_analytisch(f) for f in gruppe])
    info = dict(einheit=_iges_einheit(pfad), meldungen=list(dict.fromkeys(fehler))[:20], baugruppe=len(koerper) > 1,
                struktur=None, bauteile={})
    return koerper, info


def _iges_ebenen(r, flaechen):
    """Lose Flächen nach der IGES-Ebene (Level) ihres Eintrags gruppiert, in der Reihenfolge des ersten Auftretens.
    SolidWorks legt jedes Teil auf eine eigene Ebene (Bühler-Bühne 01.12.2026: 397 Teile auf 397 Ebenen). Alle
    Flächen zusammen genäht ließ sich berührende Teile zu einem Körper verwachsen (Rohrrahmen mit Gitterrost, je bis
    280 s Messung ohne Ergebnis) und Ringflächen an Rohrenden übrig. Liegen alle Flächen auf einer Ebene (oder ist
    keine lesbar), bleibt es bei einer Gruppe – wie vorher."""
    gruppen = {}
    try:
        tr = r.WS().TransferReader()
        for f in flaechen:
            # 1 = Fläche ist selbst Ergebnis eines Eintrags (eigene Dateien), -1 = auch innerhalb eines Ergebnisses
            # (SolidWorks: Flächen als Teil getrimmter Flächen bzw. Untergruppen)
            ent = tr.EntityFromShapeResult(f, 1) or tr.EntityFromShapeResult(f, -1)
            ebene = ent.Level() if ent is not None and hasattr(ent, "Level") else None
            gruppen.setdefault(ebene, []).append(f)
    except Exception:  # Ebenen sind Zusatz: dann alle Flächen zusammen
        return [flaechen] if flaechen else []
    if len(gruppen) < 2 or None in gruppen:
        return [flaechen] if flaechen else []
    return list(gruppen.values())


def _iges_einheit(pfad):
    """Einheit aus dem Global-Abschnitt der IGES-Datei (nur zur Information, OpenCascade rechnet in mm um)."""
    try:
        with open(pfad, encoding="latin-1", errors="replace") as f:
            kopf = "".join(z[:72] for z in f.readlines()[:60] if len(z) > 72 and z[72] == "G")
    except OSError:
        return ""
    for name, text in (("inch", "INCH"), ("mm", "MM"), ("m", "M"), ("ft", "FT"), ("cm", "CM")):
        if f"H{text}," in kopf.upper().replace(f"{len(text)}H{text}", f"H{text}"):
            return name
    return "unbekannt"


def _solid_analytisch(solid):
    """Volumenkörper aus IGES (Hubwagen: Zylinder als Drehflächen) mit umgewandelten Flächen neu nähen; nur wenn
    wieder genau ein gültiger Körper mit gleichem Volumen entsteht, sonst der Körper wie gelesen."""
    try:
        flaechen = [TopoDS.Face(f) for f in _liste(solid, TopAbs_FACE)]
        neu = [_analytisch(f) for f in flaechen]
        if all(n is f for n, f in zip(neu, flaechen)):
            return solid
        erg = [k for art, k in _naehen(neu) if art == "aus Flächenmodell genäht"]
        if len(erg) == 1 and abs(_volumen(erg[0]) - _volumen(solid)) <= 1e-3 * abs(_volumen(solid)):
            return erg[0]
    except Exception:  # Umwandlung ist Zusatz
        pass
    return solid


def _analytisch(face, tol=1e-3):
    """Fläche mit genau passender Grundfläche (Ebene, Zylinder, Kegel, Kugel, Torus) und Kanten (Gerade, Kreis) neu
    aufbauen; sonst die Fläche wie sie ist. Die Kanten der Nachbarflächen verbindet danach das Nähen."""
    try:
        from OCP.BRepTools import BRepTools
        from OCP.GeomConvert import GeomConvert_SurfToAnaSurf
        flaeche = BRep_Tool.Surface_s(face)
        if BRepAdaptor_Surface(face).GetType() not in (GeomAbs_Plane, GeomAbs_Cylinder):
            flaeche = GeomConvert_SurfToAnaSurf(flaeche).ConvertToAnalytical(tol) or flaeche
        aussen = BRepTools.OuterWire_s(face)
        draehte = [aussen] + [d for d in _liste(face, TopAbs_WIRE) if not d.IsSame(aussen)]
        neue = [_draht_analytisch(d, tol) for d in draehte]
        if flaeche is BRep_Tool.Surface_s(face) and all(n is None for n in neue):
            return face
        neue = [n or TopoDS.Wire(d) for n, d in zip(neue, draehte)]
        mf = BRepBuilderAPI_MakeFace(flaeche, neue[0], True)
        for d in neue[1:]:
            mf.Add(d)
        if not mf.IsDone():
            return face
        from OCP.ShapeFix import ShapeFix_Face
        fix = ShapeFix_Face(mf.Face())
        fix.Perform()
        f = TopoDS.Face(fix.Face())
        a, a0 = _flaeche(f), abs(_flaeche(face))
        if abs(abs(a) - a0) > 1e-3 * max(a0, 1.0):
            return face
        # Normale der neuen Fläche zeigt evtl. anders herum (Fläche negativ): wenden; die Lage im Körper richtet
        # danach das Nähen (ShapeFix_Solid)
        return TopoDS.Face(f.Reversed()) if a < 0 else f
    except Exception:  # Umwandlung ist Zusatz: dann die Fläche wie gelesen
        return face


def _draht_analytisch(draht, tol):
    """Draht mit Freiformkanten, die genau Kreis(bogen) oder Strecke sind, als solche neu (Bohrungen in IGES sind oft
    B-Splines); None, wenn nichts umzuwandeln ist."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire
    from OCP.BRepTools import BRepTools_WireExplorer
    from OCP.GeomAbs import GeomAbs_Circle
    from OCP.ShapeAnalysis import ShapeAnalysis_CanonicalRecognition
    from OCP.gp import gp_Ax2, gp_Circ, gp_Lin
    kanten, geaendert = [], False
    ex = BRepTools_WireExplorer(TopoDS.Wire(draht))
    while ex.More():
        e = ex.Current()
        ex.Next()
        c = BRepAdaptor_Curve(e)
        if c.GetType() in (GeomAbs_Line, GeomAbs_Circle):
            kanten.append(e)
            continue
        u0, u1 = c.FirstParameter(), c.LastParameter()
        p1, pm, p2 = c.Value(u0), c.Value((u0 + u1) / 2), c.Value(u1)
        rec = ShapeAnalysis_CanonicalRecognition(e)
        kreis, gerade, n = gp_Circ(), gp_Lin(), None
        if rec.IsLine(tol, gerade) and p1.Distance(p2) > tol:
            n = BRepBuilderAPI_MakeEdge(p1, p2).Edge()
        elif rec.IsCircle(tol, kreis):
            if p1.Distance(p2) < tol:
                n = BRepBuilderAPI_MakeEdge(kreis).Edge()
            else:
                for k in (kreis, gp_Circ(gp_Ax2(kreis.Location(), kreis.Axis().Direction().Reversed(),
                                                 kreis.XAxis().Direction()), kreis.Radius())):
                    m = BRepBuilderAPI_MakeEdge(k, p1, p2)
                    if m.IsDone():
                        cn = BRepAdaptor_Curve(m.Edge())
                        if cn.Value((cn.FirstParameter() + cn.LastParameter()) / 2).Distance(pm) < 10 * tol:
                            n = m.Edge()
                            break
        if n is None:
            kanten.append(e)
            continue
        kanten.append(n.Oriented(e.Orientation()))
        geaendert = True
    if not geaendert:
        return None
    mw = BRepBuilderAPI_MakeWire()
    for e in kanten:
        mw.Add(TopoDS.Edge(e))
    return mw.Wire() if mw.IsDone() else None


def _caf_uebertragen(caf):
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDocStd import TDocStd_Document
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    if not caf.Transfer(doc):
        return None
    return doc


def _name(lab):
    from OCP.TDataStd import TDataStd_Name
    n = TDataStd_Name()
    if lab.FindAttribute(TDataStd_Name.GetID_s(), n):
        text = n.Get().ToExtString().strip()
        if text and not text.startswith("=>") and not text.startswith("Open CASCADE STEP translator"):
            return text
    return ""


def _bohrungen_markiert(doc, koerper):
    """Bohrungswände der Volumenkörper, die im STEP eine eigene Farbe tragen (anders als der Körper bzw. die meisten
    seiner Flächen): {Körpernummer: [dict(achse (Punkt und Richtung, 6 Zahlen), d, farbe "#RRGGBB")]}, je Achse
    einmal. Gewindeerkennung G3 (18.12.2026): Kunden, die Gewinde farbig markieren, liefern so einen Hinweis; an der
    Messung ändert sich nichts. Namen einzelner Flächen liest der STEP-Leser nicht zuverlässig (Absturz beim Suchen
    der Teilform), sie bleiben außen vor."""
    from OCP.Quantity import Quantity_Color
    from OCP.XCAFDoc import XCAFDoc_ColorGen, XCAFDoc_ColorSurf, XCAFDoc_DocumentTool
    ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())

    def farbe(shape):
        c = Quantity_Color()
        if ct.GetColor(shape, XCAFDoc_ColorSurf, c) or ct.GetColor(shape, XCAFDoc_ColorGen, c):
            return "#" + Quantity_Color.ColorToHex_s(c, False).ToCString().upper().lstrip("#")
        return ""

    out = {}
    for nr, (art, k) in enumerate(koerper, start=1):
        if art != "Volumenkörper":
            continue
        flaechen = _liste(k, TopAbs_FACE)
        if len(flaechen) > 5000:
            continue        # sehr große Körper: nicht durchsuchen (Tempo)
        farben = [farbe(f) for f in flaechen]
        zaehl = {}
        for x in farben:
            if x:
                zaehl[x] = zaehl.get(x, 0) + 1
        # Farbe des Körpers, sonst die der meisten Flächen (ohne eigene Farbe die meisten: keine)
        haupt = farbe(k) or next((x for x, n in zaehl.items() if 2 * n >= len(flaechen)), "")
        liste, achsen = [], set()
        for f, fb in zip(flaechen, farben):
            z = _zylinder(f)
            if z is None:
                continue
            if not fb or fb == haupt or not _zylinder_innen(f, z):
                continue
            a = z.Axis()
            o, d = a.Location(), a.Direction()
            if d.X() + d.Y() + d.Z() < 0:
                d = d.Reversed()
            sch = (round(2 * z.Radius(), 2), round(d.X(), 3), round(d.Y(), 3), round(d.Z(), 3))
            # Punkt der Achse quer zur Richtung (gleiche Achse = gleicher Punkt, auch bei zwei Halbschalen)
            t = o.X() * d.X() + o.Y() * d.Y() + o.Z() * d.Z()
            p = (o.X() - t * d.X(), o.Y() - t * d.Y(), o.Z() - t * d.Z())
            schl = sch + tuple(round(x, 1) for x in p)
            if schl in achsen:
                continue
            achsen.add(schl)
            liste.append(dict(achse=[round(x, 4) for x in (*p, d.X(), d.Y(), d.Z())], d=round(2 * z.Radius(), 2),
                              farbe=fb))
        if liste:
            out[nr] = liste
    return out


def _struktur(doc, koerper, dateiname):
    """Baugruppenstruktur aus dem XCAF-Dokument. Ergebnis (struktur, bauteile):
    struktur = None (kein Baugruppe) oder {"knoten": [{id, name, eltern, menge}], "teile": [{teil_index, knoten,
    anzahl}]}: Knoten = Baugruppen (menge = Instanzen je übergeordnetem Knoten, Wurzel 1); Teile = je Knoten und
    Bauteil der erste Körper (teil_index = Körpernummer) mit Anzahl im Knoten. Weitere Instanzen derselben
    Unterbaugruppe stehen nicht noch einmal in teile, ihre Körper aber mit ihrem Pfad in bauteile.
    bauteile = {Körpernummer: (Bauteilname, Pfad, Knoten-ID)} für alle Volumenkörper."""
    from OCP.TDF import TDF_Label
    from OCP.TopLoc import TopLoc_Location
    from OCP.collections import IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher as TopTools_IndexedMapOfShape
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    from OCP.collections import Sequence_TDF_Label
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    index = TopTools_IndexedMapOfShape()
    nummer = {}
    for i, (art, k) in enumerate(koerper, start=1):
        if art == "Volumenkörper":
            nummer[index.Add(k)] = i

    def kinder(lab):
        seq = Sequence_TDF_Label()
        st.GetComponents_s(lab, seq)
        out = []
        for j in range(1, seq.Length() + 1):
            ref = TDF_Label()
            if st.GetReferredShape_s(seq.Value(j), ref):
                out.append((seq.Value(j), ref))
        return out

    def eintrag(lab):
        from OCP.TDF import TDF_Tool
        from OCP.TCollection import TCollection_AsciiString
        e = TCollection_AsciiString()
        TDF_Tool.Entry_s(lab, e)
        return e.ToCString()

    frei = Sequence_TDF_Label()
    st.GetFreeShapes(frei)
    wurzeln = [frei.Value(j) for j in range(1, frei.Length() + 1)]
    knoten, teile, bauteile = [], [], {}

    def koerper_von(lab, loc):
        """Körpernummern eines Bauteils in seiner Einbaulage."""
        out = []
        for so in _liste(st.GetShape_s(lab).Located(loc.Multiplied(st.GetShape_s(lab).Location())), TopAbs_SOLID):
            i = index.FindIndex(so)
            if i:
                out.append(nummer[i])
        if not out:     # Lage anders zusammengesetzt: über die Teilform (TShape) suchen
            for so in _liste(st.GetShape_s(lab), TopAbs_SOLID):
                for j in range(1, index.Extent() + 1):
                    if index.FindKey(j).TShape() == so.TShape() and nummer[j] not in bauteile:
                        out.append(nummer[j])
                        break
        return out

    def ablaufen(lab, loc, kid, pfad, erste):
        """Baugruppe lab (Knoten kid) durchlaufen; erste = erste Instanz dieses Knotens (Teile zählen)."""
        anzahl_bg, anzahl_teil, unter, eigene = {}, {}, {}, {}
        for komp, ref in kinder(lab):
            l2 = loc.Multiplied(st.GetLocation_s(komp))
            e = eintrag(ref)
            name = _name(ref) or (_name(komp) if not _name(komp).isdigit() else "")
            if st.IsAssembly_s(ref):
                anzahl_bg[e] = anzahl_bg.get(e, 0) + 1
                if e not in unter:
                    unter[e] = f"K{len(knoten) + 1}"
                    knoten.append(dict(id=unter[e], name=name or f"Baugruppe {len(knoten) + 1}", eltern=kid, menge=0))
                nr = anzahl_bg[e]
                ablaufen(ref, l2, unter[e], pfad + [name + (f"[{nr}]" if nr > 1 else "")], erste and nr == 1)
            else:
                anzahl_teil[e] = anzahl_teil.get(e, 0) + 1
                nr = anzahl_teil[e]
                for i in koerper_von(ref, l2):
                    bauteile[i] = (name, "/".join(pfad + [name + (f"[{nr}]" if nr > 1 else "")]), kid)
                if erste and nr == 1:
                    eigene[e] = [dict(teil_index=i, knoten=kid, anzahl=1) for i in koerper_von(ref, l2)]
                    teile.extend(eigene[e])
                elif erste:
                    for t in eigene.get(e, ()):
                        t["anzahl"] += 1
        if erste:
            for e, n in anzahl_bg.items():
                next(k for k in knoten if k["id"] == unter[e])["menge"] = n

    baugruppen = [w for w in wurzeln if st.IsAssembly_s(w)]
    if not baugruppen:
        for w in wurzeln:           # Einzelteile: nur Namen
            name = _name(w)
            for i in koerper_von(w, TopLoc_Location()):
                bauteile[i] = (name, name, "")
        return None, bauteile
    if len(wurzeln) == 1:
        knoten.append(dict(id="K1", name=_name(wurzeln[0]) or dateiname, eltern=None, menge=1))
        ablaufen(wurzeln[0], TopLoc_Location(), "K1", [knoten[0]["name"]], True)
    else:                           # mehrere freie Formen: gemeinsame Wurzel mit dem Dateinamen
        knoten.append(dict(id="K1", name=dateiname, eltern=None, menge=1))
        for w in wurzeln:
            name = _name(w)
            if st.IsAssembly_s(w):
                kid = f"K{len(knoten) + 1}"
                knoten.append(dict(id=kid, name=name or f"Baugruppe {len(knoten) + 1}", eltern="K1", menge=1))
                ablaufen(w, TopLoc_Location(), kid, [dateiname, knoten[-1]["name"]], True)
            else:
                for i in koerper_von(w, TopLoc_Location()):
                    bauteile[i] = (name, f"{dateiname}/{name}", "K1")
                    teile.append(dict(teil_index=i, knoten="K1", anzahl=1))
    return dict(knoten=knoten, teile=teile), bauteile


def _heilmeldungen(r):
    """Meldungen der Heilung beim Übertragen (C-2026-002 Paket 2, F5-Probe 03.12.2026): dict(warnungen, fehler,
    texte {Text: Anzahl}, höchstens 10). OpenCascade hängt sie an Datei-Einträge (Kantenzug, Schale), nicht an
    Körper; sie gelten deshalb je Datei. Nie eine Ausnahme."""
    out = dict(warnungen=0, fehler=0, texte={})
    zaehler = {}
    try:
        it = r.WS().TransferReader().TransientProcess().CheckList(False)
        it.Start()
        while it.More():
            c = it.Value()
            for art, n, text in (("warnungen", c.NbWarnings(), c.CWarning), ("fehler", c.NbFails(), c.CFail)):
                for i in range(1, n + 1):
                    out[art] += 1
                    t = str(text(i)).strip()
                    zaehler[t] = zaehler.get(t, 0) + 1
            it.Next()
    except Exception as e:  # noqa: BLE001 – Protokoll ist Zusatz: Grund statt still
        out["nicht_lesbar"] = type(e).__name__
    out["texte"] = dict(sorted(zaehler.items(), key=lambda x: -x[1])[:10])
    return out


def _naehen(flaechen, tol=0.01, protokoll=None):
    """Lose Flächen zu Schalen nähen; geschlossene Schalen werden Volumenkörper. protokoll (dict, C-2026-002 Paket 2)
    bekommt toleranz, flaechen, schalen, koerper, offen, natuerliche_grenze_entfernt."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid
    from OCP.ShapeFix import ShapeFix_Solid
    from OCP.TopAbs import TopAbs_SHELL
    from OCP.BRepCheck import BRepCheck_Analyzer
    naht = BRepBuilderAPI_Sewing(tol)
    for f in flaechen:
        naht.Add(f)
    naht.Perform()
    erg = naht.SewedShape()
    out = []
    grenze_weg = False
    schalen = _liste(erg, TopAbs_SHELL)
    for sh in schalen:
        sh = TopoDS.Shell(sh)
        if BRep_Tool.IsClosed_s(sh):
            ms = BRepBuilderAPI_MakeSolid(sh)
            if ms.IsDone():
                fix = ShapeFix_Solid(ms.Solid())
                fix.Perform()
                sol = _liste(fix.Shape(), TopAbs_SOLID)
                ohne = _ohne_natuerliche_grenze(ms.Solid(), sol)
                grenze_weg = grenze_weg or ohne is not sol
                sol = ohne
                if sol and BRepCheck_Analyzer(sol[0]).IsValid():
                    out.append(("aus Flächenmodell genäht", TopoDS.Solid(sol[0])))
                    continue
        out.append(("Flächenmodell offen", sh))
    # einzelne Flächen, die zu keiner Schale gehören, werden ebenfalls gemeldet (nichts still verwerfen)
    in_schalen = TopTools_IndexedMapOfShape()
    for sh in schalen:
        TopExp.MapShapes_s(sh, TopAbs_FACE, in_schalen)
    out += [("Flächenmodell offen", f) for f in _liste(erg, TopAbs_FACE) if not in_schalen.Contains(f)]
    if protokoll is not None:
        protokoll.update(toleranz=tol, flaechen=len(flaechen), schalen=len(schalen),
                         koerper=sum(a == "aus Flächenmodell genäht" for a, _ in out),
                         offen=sum(a == "Flächenmodell offen" for a, _ in out), natuerliche_grenze_entfernt=grenze_weg)
    return out


def _ohne_natuerliche_grenze(roh, sol, rel=0.01):
    """Reparierter Körper (Liste wie _liste) prüfen: hat ShapeFix das Volumen deutlich verändert, war es fast immer
    eine hinzugefügte natürliche Flächengrenze (Bühler-Bühne 01.12.2026: Rohrbogen aus IGES, Torusflächen bekamen
    den vollen Ring als Grenze, 263.289 statt 37.613 mm³; die Messung lief danach 5-11 min ohne Maße). Dann ohne diese
    Reparatur wiederholen und nehmen, wenn das Volumen dem genähten Körper entspricht und er gültig ist. Sonst bleibt
    der Körper wie repariert."""
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.ShapeFix import ShapeFix_Solid
    try:
        v0 = abs(_volumen(roh))
        if not sol or v0 <= 0 or abs(abs(_volumen(sol[0])) - v0) <= rel * v0:
            return sol
        fix = ShapeFix_Solid(TopoDS.Solid(roh))
        fix.FixShellTool().FixFaceTool().FixAddNaturalBoundMode = 0
        fix.Perform()
        neu = _liste(fix.Shape(), TopAbs_SOLID)
        if neu and abs(abs(_volumen(neu[0])) - v0) <= rel * v0 and BRepCheck_Analyzer(neu[0]).IsValid():
            return neu
    except Exception:  # Zusatzprüfung: im Zweifel der Körper wie repariert
        pass
    return sol


def lies_step(pfad):
    """Nur die messbaren Volumenkörper (auch aus Flächenmodellen genähte) einer STEP-Datei."""
    return [k for art, k in lies_step_info(pfad)[0] if art != "Flächenmodell offen"]


def _koerper_daten(t, shape, art):
    """Kenndaten eines Körpers (in Dateilage, mm) und Geometrieprüfung."""
    from OCP.BRepCheck import BRepCheck_Analyzer
    t.koerperart = art
    p = GProp_GProps()
    if art != "Flächenmodell offen":
        BRepGProp.VolumeProperties_s(shape, p)
        t.volumen = abs(p.Mass())
    t.oberflaeche = _flaeche(shape)
    for typ, attr in ((TopAbs_FACE, "n_flaechen"), (TopAbs_EDGE, "n_kanten")):
        m = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(shape, typ, m)
        setattr(t, attr, m.Extent())
    if art != "Flächenmodell offen":
        try:
            t.kennung = kennung_v2(shape, p, t.oberflaeche, t.n_flaechen, t.n_kanten)
        except Exception:       # noqa: BLE001 – der Fingerabdruck darf die Messung nie stören
            t.kennung = ""
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    if not box.IsVoid():
        a, b = box.CornerMin(), box.CornerMax()
        t.huelle = (b.X() - a.X(), b.Y() - a.Y(), b.Z() - a.Z())
    vorab = t.__dict__.pop("_gueltig_vorab", None)      # schon in _geometrie_pruefen geprüft (gleicher Körper)
    t.gueltig = BRepCheck_Analyzer(shape).IsValid() if vorab is None else vorab
    if not t.gueltig:
        t.hinweise.append("Geometrie laut Prüfung ungültig (Fehler im CAD-Modell), Messwerte prüfen")
    if art == "aus Flächenmodell genäht":
        t.hinweise.append("Flächenmodell: zu einem Volumen zusammengenäht, Messwerte prüfen")


def _liste(shape, typ):
    out = []
    ex = TopExp_Explorer(shape, typ)
    while ex.More():
        out.append(ex.Current())
        ex.Next()
    return out


# Zähler der teuren Geometrie-Operationen je Datei (Auftrag Abwicklungskern 01.12.2026, Profiling 2.2): ebene Schnitte,
# Boolesche Operationen, Treffer der Eigenschaften-Ablage. analysiere_datei setzt sie zurück und legt sie im
# Tempo-Protokoll ab (phasen["zaehler"]); an den Messwerten ändern sie nichts.
ZAEHLER = {}


def _zaehlen(name, dauer=None):
    ZAEHLER[name] = ZAEHLER.get(name, 0) + 1
    if dauer is not None:
        ZAEHLER[name + "_s"] = ZAEHLER.get(name + "_s", 0.0) + dauer


# Fläche und Volumen je Shape nur einmal rechnen (Auftrag Abwicklungskern 01.12.2026): dieselbe Fläche wurde im Mittel
# 2,6-mal gemessen (Profilmessung, Endwertung, Arten, Kantenkatalog). Schlüssel ist das Shape selbst (gleiche
# Topologie, Lage und Orientierung, IsEqual), der Wert ist das Ergebnis genau derselben Rechnung: bitgleich. Je Datei
# geleert (analysiere_datei) und höchstens EIGENSCHAFTEN_MAX Einträge (dann geleert).
EIGENSCHAFTEN_MAX = 20000
_EIGENSCHAFTEN = {}


def _gemerkt(art, shape, rechnen):
    try:
        k = (art, hash(shape))
    except TypeError:       # kein Shape (sollte nicht vorkommen): einfach rechnen
        return rechnen(shape)
    liste = _EIGENSCHAFTEN.get(k)
    if liste:
        for s, w in liste:
            if s.IsEqual(shape):
                ZAEHLER["ablage_treffer"] = ZAEHLER.get("ablage_treffer", 0) + 1
                return w
    w = rechnen(shape)
    if len(_EIGENSCHAFTEN) >= EIGENSCHAFTEN_MAX:
        _EIGENSCHAFTEN.clear()
    _EIGENSCHAFTEN.setdefault(k, []).append((shape, w))
    return w


KENNUNG_VERSION = 2
KENNUNG_HAND_MAX = 5000         # mehr Flächen: Händigkeit nicht bestimmt ("?"), Tempo
KENNUNG_SCHIEF_MIN = 1e-10      # bezogenes drittes Moment darunter: Achse symmetrisch, Händigkeit 0


def _haendigkeit(shape, p, achsen, r_max):
    """Händigkeit eines Körpers (A-2026-007 P4, Befund B07): +1/-1 für ein Teil und sein Spiegelbild, 0 wenn es mit
    seinem Spiegelbild deckungsgleich sein kann (eine Hauptachse ohne Schiefe). Dritte Momente des Volumens entlang der
    Hauptträgheitsachsen aus einem groben Netz (Satz von Gauß über die Tetraeder vom Schwerpunkt); jede Achse zeigt
    zur positiven Schiefe, das Vorzeichen der Determinante ist die Händigkeit. Lage- und drehunabhängig."""
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRepTools import BRepTools
    from OCP.TopAbs import TopAbs_REVERSED
    c = p.CentreOfMass()
    BRepMesh_IncrementalMesh(shape, r_max * 0.01, False, 0.3, True)
    s, vol = [0.0, 0.0, 0.0], 0.0
    try:
        for f in _liste(shape, TopAbs_FACE):
            ort = TopLoc_Location()
            tri = BRep_Tool.Triangulation_s(TopoDS.Face(f), ort)
            if tri is None:
                continue
            tr = ort.Transformation()
            u = [None]
            for j in range(1, tri.NbNodes() + 1):
                q = tri.Node(j).Transformed(tr)
                d = (q.X() - c.X(), q.Y() - c.Y(), q.Z() - c.Z())
                u.append(tuple((d[0] * e[0] + d[1] * e[1] + d[2] * e[2]) / r_max for e in achsen))
            umdrehen = f.Orientation() == TopAbs_REVERSED
            for j in range(1, tri.NbTriangles() + 1):
                i1, i2, i3 = tri.Triangle(j).Get()
                if umdrehen:
                    i2, i3 = i3, i2
                a, b, k = u[i1], u[i2], u[i3]
                v = (a[0] * (b[1] * k[2] - b[2] * k[1]) - a[1] * (b[0] * k[2] - b[2] * k[0])
                     + a[2] * (b[0] * k[1] - b[1] * k[0])) / 6
                vol += v
                for n in range(3):
                    x, y, z = a[n], b[n], k[n]
                    s[n] += v * (x ** 3 + y ** 3 + z ** 3 + x * x * (y + z) + y * y * (x + z) + z * z * (x + y)
                                 + x * y * z) / 20
    finally:
        BRepTools.Clean_s(shape)
    if abs(vol) < 1e-12:
        return "?"
    s = [x / vol for x in s]        # Vorzeichen des Netzes (umgedrehter Körper) gleicht sich so aus
    if min(abs(x) for x in s) < KENNUNG_SCHIEF_MIN:
        return "0"
    e = [tuple(x * (1 if s[n] > 0 else -1) for x in achsen[n]) for n in range(3)]
    det = (e[0][0] * (e[1][1] * e[2][2] - e[1][2] * e[2][1]) - e[0][1] * (e[1][0] * e[2][2] - e[1][2] * e[2][0])
           + e[0][2] * (e[1][0] * e[2][1] - e[1][1] * e[2][0]))
    return "+" if det > 0 else "-"


def kennung_v2(shape, p, oberflaeche, n_flaechen, n_kanten):
    """Fingerabdruck v2 eines Volumenkörpers (A-2026-007 P4, Befund B07) für das Lernen: Trägheitsradien um die
    Hauptachsen (unterscheiden die Lage von Bohrungen), Volumen, Oberfläche, Flächen- und Kantenzahl und Händigkeit
    (unterscheidet gespiegelte Teile). Verschobene oder gedrehte Kopien bekommen denselben Text. p = Volumen-
    eigenschaften (GProp_GProps); "" ohne Volumen."""
    v = abs(p.Mass())
    if v <= 1e-6:
        return ""
    pp = p.PrincipalProperties()
    momente = pp.Moments()
    roh = [pp.FirstAxisOfInertia(), pp.SecondAxisOfInertia(), pp.ThirdAxisOfInertia()]
    r = [math.sqrt(max(m, 0.0) / v) for m in momente]
    folge = sorted(range(3), key=lambda i: r[i])
    achsen = [(roh[i].X(), roh[i].Y(), roh[i].Z()) for i in folge]
    hand = "?" if n_flaechen > KENNUNG_HAND_MAX else _haendigkeit(shape, p, achsen, max(r) or 1.0)
    return "|".join([str(KENNUNG_VERSION)] + [f"{r[i]:.2f}" for i in folge]
                    + [f"{v / 10:.0f}", f"{oberflaeche / 10:.0f}", str(n_flaechen), str(n_kanten), hand])


def _flaeche_rechnen(shape):
    p = GProp_GProps()
    BRepGProp.SurfaceProperties_s(shape, p)
    return p.Mass()


def _flaeche(shape):
    return _gemerkt("A", shape, _flaeche_rechnen)


def _kantenlaenge(kante):
    return kurvenlaenge(BRepAdaptor_Curve(TopoDS.Edge(kante)))


BILANZ_TOL = 0.01      # mm: so weit darf die Summe der Konturkanten von der Summe aller Schnittkanten abweichen


def _schneidweg_bilanz(kanten_info, art, liste, enden):
    """Schneidweg-Bilanz (Master-Auftrag 25.11.2026, Paket P3): jede Kante zwischen Außenmantel ("A") und einer
    Schnittfläche ("S") ist eine geschnittene Kante und muss zu genau einer Kontur gehören (Innenkontur, Gravur oder
    Ende). Zählt fehlende (keiner Kontur zugeordnet) und doppelte (mehreren zugeordnet) Kanten und vergleicht die
    Kantenlängen. Nur Prüfung: ändert keinen Messwert. Ergebnis: dict(kanten, fehlt, doppelt, laenge_kanten,
    laenge_konturen, ok)."""
    km = TopTools_IndexedMapOfShape()
    laengen = []
    for e, fi in kanten_info:
        arten = {art[f] for f in fi}
        if "A" in arten and "S" in arten and km.FindIndex(e) == 0:
            km.Add(e)
            laengen.append(_kantenlaenge(e))
    zaehler = [0] * len(laengen)
    fremd = 0
    gruppen = [liste.kanten.get(id(d), ()) for d in liste] + [enden[k][2] for k in enden]
    for gruppe in gruppen:
        for e in gruppe:
            i = km.FindIndex(e)
            if i:
                zaehler[i - 1] += 1
            else:
                fremd += 1
    fehlt = [i for i, n in enumerate(zaehler) if n == 0]
    doppelt = [i for i, n in enumerate(zaehler) if n > 1]
    lk = sum(laengen)
    lz = sum(laengen[i] * n for i, n in enumerate(zaehler))
    return dict(kanten=len(laengen), fehlt=len(fehlt), doppelt=len(doppelt), fremd=fremd,
                laenge_fehlt=round(sum(laengen[i] for i in fehlt), 3), laenge_kanten=round(lk, 3),
                laenge_konturen=round(lz, 3),
                ok=not fehlt and not doppelt and not fremd and abs(lk - lz) <= BILANZ_TOL)


def _bilanz_melden(t):
    """Ergebnis der Schneidweg-Bilanz in die Erkennungssicherheit (Spalte sicherheit, schneidweg=geprüft bzw.
    wahrscheinlich) und bei einem Befund als Hinweis – nie still übergehen. Ändert keinen Messwert."""
    b = t.bilanz or {}
    if b.get("ok"):
        t.sicherheit["schneidweg"] = "geprüft"
        return
    t.sicherheit["schneidweg"] = "wahrscheinlich"
    if b.get("fehler"):
        t.hinweise.append(f"Schneidweg-Bilanz nicht gerechnet ({b['fehler']}), Schneidweg bitte prüfen")
        return
    teile = []
    if b.get("fehlt"):
        teile.append(f"{b['fehlt']} Schnittkante(n) ohne Kontur ({b['laenge_fehlt']:.1f} mm)")
    if b.get("doppelt"):
        teile.append(f"{b['doppelt']} Kante(n) in mehreren Konturen")
    if b.get("fremd"):
        teile.append(f"{b['fremd']} Konturkante(n) nicht auf einer Schnittfläche")
    if not teile:
        teile.append(f"Konturkanten {b.get('laenge_konturen')} mm statt {b.get('laenge_kanten')} mm")
    t.hinweise.append("Schneidweg-Bilanz: " + ", ".join(teile) + " – Schneidweg bitte prüfen")


def _vec(d):
    return gp_Vec(d.X(), d.Y(), d.Z())


def _netz_dreiecke(shape, abw):
    """Dreiecke eines groben Netzes als (Fläche, Normale). Unabhängig davon, wie das CAD die Flächen speichert
    (Ebene, Zylinder oder Freiformfläche). Das Netz wird danach wieder entfernt."""
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRepTools import BRepTools
    from OCP.TopLoc import TopLoc_Location
    BRepMesh_IncrementalMesh(shape, abw, False, 0.3, True)
    out = []
    for f in _liste(shape, TopAbs_FACE):
        ort = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(TopoDS.Face(f), ort)
        if tri is None:
            continue
        tr = ort.Transformation()
        p = [None] + [tri.Node(j).Transformed(tr) for j in range(1, tri.NbNodes() + 1)]
        for j in range(1, tri.NbTriangles() + 1):
            i1, i2, i3 = tri.Triangle(j).Get()
            n = gp_Vec(p[i1], p[i2]).Crossed(gp_Vec(p[i1], p[i3]))
            m = n.Magnitude()
            if m > 1e-12:
                out.append((m / 2, n.Divided(m)))
    BRepTools.Clean_s(shape)
    return out


def _eigen3(m):
    """Eigenwerte und -vektoren (Spalten) einer symmetrischen 3x3-Matrix (Jacobi-Verfahren)."""
    a = [list(r) for r in m]
    v = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    for _ in range(60):
        p, q = max(((0, 1), (0, 2), (1, 2)), key=lambda ij: abs(a[ij[0]][ij[1]]))
        if abs(a[p][q]) <= 1e-14 * (abs(a[0][0]) + abs(a[1][1]) + abs(a[2][2])) + 1e-300:
            break
        th = (a[q][q] - a[p][p]) / (2 * a[p][q])
        tt = (1 if th >= 0 else -1) / (abs(th) + math.sqrt(th * th + 1))
        c = 1 / math.sqrt(tt * tt + 1)
        s = tt * c
        j = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
        j[p][p], j[q][q], j[p][q], j[q][p] = c, c, s, -s
        a = [[sum(j[k][i] * a[k][l] * j[l][jj] for k in range(3) for l in range(3)) for jj in range(3)]
             for i in range(3)]
        v = [[sum(v[i][k] * j[k][jj] for k in range(3)) for jj in range(3)] for i in range(3)]
    return [a[i][i] for i in range(3)], v


def _achse_grob(solid, alle=False):
    """Rohrachse aus den Flächennormalen: Mantelflächen (außen, innen) stehen parallel zur Achse, ihre Normalen
    also senkrecht dazu. Die Achse ist die Richtung, zu der die Normalen (flächengewichtet) am wenigsten zeigen
    = Eigenvektor zum kleinsten Eigenwert von Σ Fläche·n·nᵀ. Funktioniert auch bei Freiformflächen."""
    box = Bnd_Box()
    BRepBndLib.Add_s(solid, box, False)
    p0, p1 = box.CornerMin(), box.CornerMax()
    diag = p0.Distance(p1)
    tris = _netz_dreiecke(solid, max(0.01, diag / 2000))
    m = [[0.0] * 3 for _ in range(3)]
    for fl, n in tris:
        k = (n.X(), n.Y(), n.Z())
        for i in range(3):
            for j in range(3):
                m[i][j] += fl * k[i] * k[j]
    werte, vek = _eigen3(m)
    achsen = []
    for i in sorted(range(3), key=lambda k: werte[k]):
        achse = gp_Vec(vek[0][i], vek[1][i], vek[2][i]).Normalized()
        # Richtung festlegen (sonst zufällig): größter Anteil positiv. Ende A liegt damit in der Datei vorn
        # (kleinere Koordinate in der Hauptrichtung des Rohrs).
        k = max((achse.X(), achse.Y(), achse.Z()), key=abs)
        if k < 0:
            achse.Reverse()
        achsen.append(achse)
    mitte = gp_Pnt((p0.X() + p1.X()) / 2, (p0.Y() + p1.Y()) / 2, (p0.Z() + p1.Z()) / 2)
    # alle=True: alle drei Eigenvektoren als Achskandidaten (bester zuerst), z. B. wenn große Anbauteile die
    # Normalenverteilung verschieben
    return (achsen, mitte) if alle else (achsen[0], mitte)


def _transformiere(shape, ax3):
    """Shape in das System ax3 (Z = Rohrachse) umrechnen."""
    tr = gp_Trsf()
    tr.SetTransformation(ax3)
    return BRepBuilderAPI_Transform(shape, tr, True).Shape()


def _global(ax3, x, y, z):
    """Lokale Koordinaten in ax3 als globaler Punkt."""
    o, dx, dy, dz = ax3.Location(), ax3.XDirection(), ax3.YDirection(), ax3.Direction()
    return gp_Pnt(o.X() + x * dx.X() + y * dy.X() + z * dz.X(), o.Y() + x * dx.Y() + y * dy.Y() + z * dz.Y(),
                  o.Z() + x * dx.Z() + y * dy.Z() + z * dz.Z())


def _z_bereich(shape):
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    return box.CornerMin().Z(), box.CornerMax().Z()


SCHNITT_FILTER_AB = 150     # Flächen: ab so vielen schneidet _schnitt nur die Flächen, deren Höhe z enthält
_SCHNITT_FL = {}            # id(shape) -> (shape, [(z0, z1, Fläche), …]); Shapes werden nicht mehr geändert


def _flaechen_z(shape):
    """Flächen mit ihrem Bereich in Z (Hüllquader samt Toleranz, eher zu groß), je Shape einmal."""
    e = _SCHNITT_FL.get(id(shape))
    if e is not None and e[0] is shape:
        return e[1]
    out = []
    for f in _liste(shape, TopAbs_FACE):
        b = Bnd_Box()
        BRepBndLib.Add_s(f, b, False)
        if not b.IsVoid():
            out.append((b.CornerMin().Z(), b.CornerMax().Z(), f))
    if len(_SCHNITT_FL) > 40:
        _SCHNITT_FL.clear()
    _SCHNITT_FL[id(shape)] = (shape, out)
    return out


def _schnitt_flaechen(shape, z, tol=0.01):
    """Bei vielen Flächen (Schrift-Gravur: Tausende kleine Flächen, Patrick 29.10.2026) nur die Flächen, die die
    Ebene Z = z erreichen können, als Verbund – der Schnitt ist derselbe (die anderen Flächen liegen ganz darüber oder
    darunter), aber ohne jede Fläche einzeln gegen die Ebene zu prüfen. Sonst das Shape selbst."""
    fl = _flaechen_z(shape)
    if len(fl) < SCHNITT_FILTER_AB:
        return shape
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    c = TopoDS_Compound()
    bb = BRep_Builder()
    bb.MakeCompound(c)
    for z0, z1, f in fl:
        if z0 - tol <= z <= z1 + tol:
            bb.Add(c, f)
    return c


SCHNITTE_MERKEN = True      # Querschnitt-Suche: gleiche Lagen nur einmal schneiden (False = wie vor 10.11.2026)


def _schnitt(shape, z):
    """Konturen der Schnittebene Z = z, größte zuerst: Liste (Fläche, Draht, Schwerpunkt x, y)."""
    uhr = time.perf_counter()
    try:
        return _schnitt_rechnen(shape, z)
    finally:
        _zaehlen("schnitte", time.perf_counter() - uhr)


# G-B (Patrick 01.12.2026): an Freiformflächen (B-Spline, Extrusion, …) rechnet OpenCascade die Schnittkurve ohne
# Approximation nur grob; der Querschnitt hing von der Lage im Raum ab (R02 bis 0,7 %). Mit Approximation ist er lageunabhängig
# und trifft den Sollwert. Körper nur aus Ebenen/Zylindern/Kegeln/Tori bleiben unverändert (bitgleich).
SCHNITT_FREIFORM_GENAU = True
_FREIFORM = {}                  # id(shape) -> (shape, bool)
_ANALYTISCH_TYPEN = (GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_Cone, GeomAbs_Torus)


def _hat_freiform(shape):
    e = _FREIFORM.get(id(shape))
    if e is not None and e[0] is shape:
        return e[1]
    frei = any(BRepAdaptor_Surface(TopoDS.Face(f)).GetType() not in _ANALYTISCH_TYPEN
               for f in _liste(shape, TopAbs_FACE))
    if len(_FREIFORM) > 40:
        _FREIFORM.clear()
    _FREIFORM[id(shape)] = (shape, frei)
    return frei


def _schnitt_rechnen(shape, z):
    sec = BRepAlgoAPI_Section(_schnitt_flaechen(shape, z), gp_Pln(gp_Pnt(0, 0, z), gp_Dir(0, 0, 1)), False)
    if SCHNITT_FREIFORM_GENAU and _hat_freiform(shape):
        sec.Approximation(True)
    sec.SetRunParallel(True)   # Freiformflächen schneiden ist langsam
    sec.Build()
    kanten = TopTools_HSequenceOfShape()
    for e in _liste(sec.Shape(), TopAbs_EDGE):
        kanten.Append(e)
    if kanten.Length() == 0:
        return []
    wires = ShapeAnalysis_FreeBounds.ConnectEdgesToWires_s(kanten, 1e-4, False)
    out = []
    for i in range(1, wires.Length() + 1):
        w = TopoDS.Wire(wires.Value(i))
        mf = BRepBuilderAPI_MakeFace(w, True)
        if not mf.IsDone():
            continue
        p = GProp_GProps()
        BRepGProp.SurfaceProperties_s(mf.Face(), p)
        c = p.CentreOfMass()
        out.append((abs(p.Mass()), w, c.X(), c.Y()))
    out.sort(key=lambda x: -x[0])
    return out


def _querschnitt_daten(ws):
    """Netto-Fläche und Schwerpunkt eines Schnitts (größte Kontur außen, alle anderen innen). Liegt eine Kontur
    neben statt in der größten (Schnitt durch einen langen Ausschnitt zerfällt in Stücke), ist es kein Regel-
    querschnitt: Fläche 0 (sonst Netto-Fläche ≈ 0 und ein Schwerpunkt weit außerhalb, die Achse kippt weg)."""
    netto = ws[0][0] - sum(w[0] for w in ws[1:])
    if netto <= 1e-6 * ws[0][0] or any(not _innen_liegend(w[1], ws[0][1]) for w in ws[1:]):
        return 0.0, 0.0, 0.0
    sx = ws[0][0] * ws[0][2] - sum(w[0] * w[2] for w in ws[1:])
    sy = ws[0][0] * ws[0][3] - sum(w[0] * w[3] for w in ws[1:])
    return netto, sx / netto, sy / netto


def _querschnitt_gruppen(lok, zmin, zmax, n):
    """Schnitte an n Stellen, gruppiert nach Konturanzahl und Fläche: Liste von Gruppen [(z, Konturen, Fläche,
    Schwerpunkt x, y)]."""
    schnitte = []
    for i in range(n):
        z = zmin + (i + 0.537) / (n + 0.1) * (zmax - zmin)
        ws = _schnitt(lok, z)
        if ws:
            netto, cx, cy = _querschnitt_daten(ws)
            if netto > 0:
                schnitte.append((z, ws, netto, cx, cy))
    gruppen = []
    for s in schnitte:
        for g in gruppen:
            if len(g[0][1]) == len(s[1]) and abs(g[0][2] - s[2]) <= 0.002 * g[0][2]:
                g.append(s)
                break
        else:
            gruppen.append([s])
    return gruppen


def _regelquerschnitt(lok, zmin, zmax, n=7):
    """Schnitte an n Stellen; die häufigste Kombination aus Konturanzahl und Fläche ist der Regelquerschnitt
    (Schnitte durch Bohrungen o. ä. weichen ab). Ergebnis: Liste (z, Konturen, Fläche, Schwerpunkt x, y)."""
    gruppen = _querschnitt_gruppen(lok, zmin, zmax, n)
    if not gruppen:
        return [] if n >= REGEL_DICHT else _regelquerschnitt(lok, zmin, zmax, REGEL_DICHT)
    beste = max(gruppen, key=lambda g: (len(g), g[0][2]))
    if len(beste) < 3 and n < REGEL_DICHT:
        # viele Ausschnitte (Rohr voller Langlöcher): die meisten Schnitte treffen ein Merkmal, dichter suchen, damit
        # die Achse aus drei gleichen Querschnitten sicher ist
        dicht = _regelquerschnitt(lok, zmin, zmax, REGEL_DICHT)
        if len(dicht) > len(beste):
            beste = dicht       # weiter unten trotzdem prüfen, ob es nur der offene Querschnitt eines Fensters ist
    if len(beste[0][1]) == 1 and n < REGEL_DICHT and (
            any(len(g[0][1]) >= 2 and g[0][2] > beste[0][2] * 1.002 for g in gruppen) or any(
            len(_schnitt(lok, zmin + f * (zmax - zmin)) or ()) >= 2 for f in (0.01, 0.03, 0.97, 0.99))):
        # offener Querschnitt: auch ein Rohr mit einem langen Fenster (Patrick 27.10.2026, größere Ausschnitte) – alle
        # Schnitte treffen das Fenster, der Schwerpunkt liegt neben der Rohrmitte. Gibt es an anderer Stelle (meist
        # nahe den Enden) mindestens zwei gleiche geschlossene Querschnitte mit größerer Fläche, sind sie der Regel-
        # querschnitt (ein Ausschnitt nimmt nur Werkstoff weg). Dicht gesucht wird nur, wenn ein Probeschnitt nahe
        # den Enden geschlossen ist (offene Profile und Vollmaterial sonst ohne Mehraufwand) oder schon einer der
        # Schnitte (Patrick 30.10.2026: Quadratrohr mit Gehrungen an beiden Enden und Fenster – die Probeschnitte
        # an den Enden liegen in den Gehrungen, alles lag 3 mm daneben)
        zu = [g for g in _querschnitt_gruppen(lok, zmin, zmax, REGEL_DICHT)
              if len(g) >= 2 and len(g[0][1]) >= 2 and g[0][2] > beste[0][2] * 1.002]
        if zu:
            return max(zu, key=lambda g: (g[0][2], len(g)))
    return beste


REGEL_DICHT = 41      # Schnitte, wenn bei 7 Schnitten keine drei gleichen Regelquerschnitte gefunden werden


MIN_RECHTECK_TOL = 0.08     # Anteil: so viel größer darf das umschreibende Rechteck einer kantenparallelen Lage sein


def _min_rechteck(pts, kanten_lage=False):
    """Drehwinkel des flächenkleinsten umschreibenden Rechtecks (über die konvexe Hülle); kanten_lage (nur
    Profilquerschnitt): bei fast gleicher Fläche die Lage an den Hüllkanten."""
    pts = sorted(set((round(x, 6), round(y, 6)) for x, y in pts))
    if len(pts) < 3:
        return 0.0

    def kreuz(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    unten, oben = [], []
    for p in pts:
        while len(unten) >= 2 and kreuz(unten[-2], unten[-1], p) <= 0:
            unten.pop()
        unten.append(p)
    for p in reversed(pts):
        while len(oben) >= 2 and kreuz(oben[-2], oben[-1], p) <= 0:
            oben.pop()
        oben.append(p)
    huelle = unten[:-1] + oben[:-1]
    kanten = [(huelle[i], huelle[(i + 1) % len(huelle)]) for i in range(len(huelle))]
    lagen = []
    for (x1, y1), (x2, y2) in kanten:
        w = math.atan2(y2 - y1, x2 - x1)
        c, s = math.cos(w), math.sin(w)
        us = [x * c + y * s for x, y in huelle]
        vs = [-x * s + y * c for x, y in huelle]
        du, dv = max(us) - min(us), max(vs) - min(vs)
        lagen.append((du * dv, w if du >= dv else w + math.pi / 2, w))
    best = min(lagen, key=lambda x: x[0])
    # fast gleich klein (MIN_RECHTECK_TOL): die Lage, an der die meisten Hüllkanten parallel/senkrecht anliegen. Ein
    # gleichschenkliger Winkel mit Biegeradius (Kant-L 50x50x3) hat diagonal ein etwas kleineres Rechteck (70,7 × 35)
    # als in Schenkelrichtung (50 × 50); gemessen wird er in Schenkelrichtung (Patrick 03.11.2026, Kantprofile).
    def anliegend(w):
        n = 0.0
        for (x1, y1), (x2, y2) in kanten:
            lg = math.hypot(x2 - x1, y2 - y1)
            if lg > 0 and abs(math.sin(2 * (math.atan2(y2 - y1, x2 - x1) - w))) < 1e-3:
                n += lg
        return n
    nah = [x for x in lagen if x[0] <= best[0] * (1 + MIN_RECHTECK_TOL)]
    if kanten_lage and len(nah) > 1:
        wahl = max(nah, key=lambda x: (anliegend(x[2]), -x[0]))
        umfang = sum(math.hypot(x2 - x1, y2 - y1) for (x1, y1), (x2, y2) in kanten)
        # nur bei echten geraden Seiten (mind. ein Viertel des Umfangs; ein Rundrohr bleibt wie bisher)
        if anliegend(wahl[2]) > max(anliegend(best[2]) + 1e-6, 0.25 * umfang):
            best = wahl
    return best[1]


def _vieleck(draht, tol=0.05):
    """(Seitenzahl n, Schlüsselweite, Seitenlänge) [mm], wenn die Außenkontur ein regelmäßiges Vieleck mit 5 bis 12
    geraden, gleich langen Seiten und Ecken auf einem Kreis ist (Sechs-/Achtkantrohr, AA-08); sonst None."""
    kanten = _liste(draht, TopAbs_EDGE)
    if not 5 <= len(kanten) <= 12:
        return None
    pts, laengen = [], []
    for e in kanten:
        c = BRepAdaptor_Curve(TopoDS.Edge(e))
        if c.GetType() != GeomAbs_Line:
            return None
        p = c.Value(c.FirstParameter())
        pts.append((p.X(), p.Y()))
        laengen.append(_kantenlaenge(e))
    n = len(pts)
    mx, my = sum(x for x, _ in pts) / n, sum(y for _, y in pts) / n
    radien = [math.hypot(x - mx, y - my) for x, y in pts]
    if max(laengen) - min(laengen) > tol or max(radien) - min(radien) > tol:
        return None
    kante = sum(laengen) / n
    return n, round(kante / math.tan(math.pi / n), 2), round(kante, 2)


def _strecken(draht, schritt=0.5):
    """Kontur als Polygonzug-Strecken (x1, y1, x2, y2) in der XY-Ebene, Teilung höchstens 'schritt' mm
    (Gerade: 1 mm, damit Punkte auch in der Mitte langer Seiten liegen)."""
    out = []
    for e in _liste(draht, TopAbs_EDGE):
        c = BRepAdaptor_Curve(TopoDS.Edge(e))
        lg = _kantenlaenge(e)
        n = max(2, min(2000, int(lg / (1.0 if c.GetType() == GeomAbs_Line else schritt)) + 1))
        u0, u1 = c.FirstParameter(), c.LastParameter()
        q = [c.Value(u0 + (u1 - u0) * k / n) for k in range(n + 1)]
        out += [(a.X(), a.Y(), b.X(), b.Y()) for a, b in zip(q, q[1:])]
    return out


def _abst_strecke(x, y, s):
    x1, y1, x2, y2 = s
    dx, dy = x2 - x1, y2 - y1
    ll = dx * dx + dy * dy
    u = 0.0 if ll == 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / ll))
    return math.hypot(x - x1 - u * dx, y - y1 - u * dy)


# --- Materialdicke je Schnitt (Patrick 03.12.2026: Vorschub nach der echten Wanddicke je Schnitt) -----------------
DICKE_KLASSE = 0.1          # mm: Dicken im Dickenprofil auf so viel gerundet
DICKE_ANTEIL_MIN = 0.005    # kleinere Anteile (Ecken, Übergänge) fallen weg
DICKE_MAX_FAKTOR = 3.0      # längerer Strahl = entlang einer Wand (Stirnseite einer Lippe): keine Schnittdicke


def _ring_links_innen(ring):
    """True, wenn das Innere des Rings links der Strecken liegt (Ring gegen den Uhrzeigersinn)."""
    return sum(x1 * y2 - x2 * y1 for x1, y1, x2, y2 in ring) > 0


def _strahl_dicke(px, py, nx, ny, alle):
    """Abstand vom Punkt (px, py) in Richtung (nx, ny) bis zur nächsten Strecke aus alle (ab 0,001 mm) oder None."""
    best = None
    for x1, y1, x2, y2 in alle:
        ex, ey = x2 - x1, y2 - y1
        den = nx * ey - ny * ex
        if abs(den) < 1e-12:
            continue
        wx, wy = x1 - px, y1 - py
        tt = (wx * ey - wy * ex) / den
        uu = (wx * ny - wy * nx) / den
        if tt > 1e-3 and -1e-9 <= uu <= 1 + 1e-9 and (best is None or tt < best):
            best = tt
    return best


def _dicke_an_strecke(st, links, alle, f=0.5):
    x1, y1, x2, y2 = st
    lg = math.hypot(x2 - x1, y2 - y1)
    if lg <= 0:
        return None, 0.0
    nx, ny = (-(y2 - y1) / lg, (x2 - x1) / lg) if links else ((y2 - y1) / lg, -(x2 - x1) / lg)
    return _strahl_dicke(x1 + f * (x2 - x1), y1 + f * (y2 - y1), nx, ny, alle), lg


def dicken_profil(ring, alle, wand):
    """Dickenprofil eines Querschnitts: {Dicke [mm]: Anteil an der Länge des Außenumrisses}. Je Strecke des Rings ein
    Strahl senkrecht nach innen bis zur nächsten Kante = Dicke, durch die der Laser dort schneidet. Strahlen länger
    als DICKE_MAX_FAKTOR × Wand laufen entlang einer Wand (Stirnseite) und zählen nicht."""
    if not ring or not wand or wand <= 0:
        return {}
    links = _ring_links_innen(ring)
    summe, je = 0.0, {}
    for st in ring:
        d, lg = _dicke_an_strecke(st, links, alle)
        if d is None or d > DICKE_MAX_FAKTOR * wand:
            continue
        k = round(round(d / DICKE_KLASSE) * DICKE_KLASSE, 2)
        je[k] = je.get(k, 0.0) + lg
        summe += lg
    if summe <= 0:
        return {}
    je = {k: v / summe for k, v in je.items() if v / summe >= DICKE_ANTEIL_MIN}
    s2 = sum(je.values()) or 1.0
    return {f"{k:g}": round(v / s2, 4) for k, v in sorted(je.items())}


def dicke_an_punkt(ring, alle, px, py, wand):
    """Materialdicke an der Stelle des Außenumrisses, die (px, py) am nächsten liegt (Kontur am Mantel), oder None."""
    if not ring or not wand or wand <= 0:
        return None
    st = min(ring, key=lambda s_: _abst_strecke(px, py, s_))
    x1, y1, x2, y2 = st
    ll = (x2 - x1) ** 2 + (y2 - y1) ** 2
    f = 0.5 if ll == 0 else max(0.0, min(1.0, ((px - x1) * (x2 - x1) + (py - y1) * (y2 - y1)) / ll))
    f = min(max(f, 0.01), 0.99)
    d, _ = _dicke_an_strecke(st, _ring_links_innen(ring), alle, f)
    return round(d, 2) if d is not None and d <= DICKE_MAX_FAKTOR * wand else None


def _dicken_setzen(t, kopf, liste, ring, alle, punkt):
    """Dickenprofil an die Enden (dicken) und Dicke an die Konturen (dicke), nur wenn die Dicke irgendwo um mehr als
    DICKE_KLASSE von der Wand abweicht (Teile mit gleichmäßiger Wand bleiben wie bisher). punkt(d) -> (x, y) oder None.
    Fehler stören die Messung nie."""
    try:
        prof = dicken_profil(ring, alle, t.wandstaerke)
        if not prof or all(abs(float(k) - t.wandstaerke) <= DICKE_KLASSE + 1e-9 for k in prof):
            return
        for e in kopf:
            e["dicken"] = prof
        for d in liste:
            p = punkt(d)
            if p is not None and d.get("art") not in ("Gravur",):
                dk = dicke_an_punkt(ring, alle, p[0], p[1], t.wandstaerke)
                if dk is not None:
                    d["dicke"] = dk
    except Exception:  # noqa: BLE001 – Zusatz für die Laserzeit, die Messung bleibt
        return


RASTER = 2.0          # mm, Zellgröße des Rasters für Abstände Punkt–Polygonzug
RASTER_AB = 64        # erst ab so vielen Strecken lohnt das Raster
RASTER_RINGE = 6      # weiter entfernt (über 12 mm): alle Strecken durchgehen
_RASTER = {}          # id(strecken) -> (strecken, Raster); die Listen werden nach dem Anlegen nicht mehr geändert


def _raster(strecken):
    """Strecken nach Rasterzellen (jede Strecke in allen Zellen ihres Hüllrechtecks). Für Abstände wird nur in den
    Zellen um den Punkt gerechnet – mit derselben Formel (_abst_strecke), nur weit entfernte Strecken entfallen, die
    nachweislich nicht die nächsten sind: gleiche Werte wie jeder gegen jeden (Performance-Audit 22.10.2026)."""
    eintrag = _RASTER.get(id(strecken))
    if eintrag is not None and eintrag[0] is strecken and eintrag[2] == len(strecken):
        return eintrag[1]
    zellen = {}
    if not all(math.isfinite(v) for st in strecken for v in st):
        return None
    for i, (x1, y1, x2, y2) in enumerate(strecken):
        for ix in range(math.floor(min(x1, x2) / RASTER), math.floor(max(x1, x2) / RASTER) + 1):
            for iy in range(math.floor(min(y1, y2) / RASTER), math.floor(max(y1, y2) / RASTER) + 1):
                zellen.setdefault((ix, iy), []).append(i)
    if len(_RASTER) > 200:
        _RASTER.clear()
    _RASTER[id(strecken)] = (strecken, zellen, len(strecken))
    return zellen


def _ring(cx, cy, r):
    if r == 0:
        yield cx, cy
        return
    for ix in range(cx - r, cx + r + 1):
        yield ix, cy - r
        yield ix, cy + r
    for iy in range(cy - r + 1, cy + r):
        yield cx - r, iy
        yield cx + r, iy


def _abstand_zug(x, y, strecken):
    if len(strecken) < RASTER_AB or not (math.isfinite(x) and math.isfinite(y)):
        return min(_abst_strecke(x, y, s) for s in strecken)
    zellen = _raster(strecken)
    if zellen is None:
        return min(_abst_strecke(x, y, s) for s in strecken)
    cx, cy = math.floor(x / RASTER), math.floor(y / RASTER)
    best = math.inf
    for r in range(RASTER_RINGE + 1):
        for z in _ring(cx, cy, r):
            for i in zellen.get(z, ()):
                d = _abst_strecke(x, y, strecken[i])
                if d < best:
                    best = d
        # nicht besuchte Zellen liegen mindestens r·RASTER vom Punkt entfernt
        if best <= r * RASTER - 1e-6:
            return best
    return min(_abst_strecke(x, y, s) for s in strecken)


MAX_PROBE = 16       # Strecken für die obere Schranke in _max_abstand_zug


def _max_abstand_zug(punkte, strecken):
    """Größter Abstand der Punkte [(x, y)] zum Polygonzug (mindestens 0), gleicher Wert wie
    max(_abstand_zug(x, y, strecken) for …): Ein Punkt, dessen Abstand zu einigen Strecken (obere Schranke seines
    Abstands) nicht über dem bisherigen Größtwert liegt, kann ihn nicht erhöhen und wird nicht genau gerechnet. Die
    Punkte mit der größten Schranke zuerst (Anbauteil weit außen: sonst je Punkt alle Strecken, STEP-Tempo
    12.11.2026)."""
    if not punkte or not strecken:
        return 0.0
    schritt = max(1, len(strecken) // MAX_PROBE)
    probe = strecken[::schritt]
    schranken = sorted(((min(_abst_strecke(x, y, s) for s in probe), x, y) for x, y in punkte), reverse=True)
    best = 0.0
    for ob, x, y in schranken:
        if ob <= best:
            break           # absteigend sortiert: alle weiteren ebenso
        d = _abstand_zug(x, y, strecken)
        if d > best:
            best = d
    return best


def _nah_zug(x, y, strecken, tol):
    if len(strecken) < RASTER_AB or tol > RASTER * (RASTER_RINGE - 2) or not (math.isfinite(x) and math.isfinite(y)):
        return any(_abst_strecke(x, y, s) < tol for s in strecken)
    zellen = _raster(strecken)
    if zellen is None:
        return any(_abst_strecke(x, y, s) < tol for s in strecken)
    cx, cy = math.floor(x / RASTER), math.floor(y / RASTER)
    # eine Strecke näher als tol berührt eine Zelle höchstens ceil(tol/RASTER) Zellen weiter (+1 Sicherheit)
    return any(_abst_strecke(x, y, strecken[i]) < tol for r in range(math.ceil(tol / RASTER) + 2)
               for z in _ring(cx, cy, r) for i in zellen.get(z, ()))


def _zylinder(face, tol=1e-3):
    """Zylinder (gp_Cylinder) einer Fläche oder None. Freiformflächen werden versuchsweise in einen Zylinder
    umgerechnet (Abweichung höchstens tol mm), weil manche CAD-Systeme auch Bohrungen als B-Spline exportieren."""
    sf = BRepAdaptor_Surface(TopoDS.Face(face))
    if sf.GetType() == GeomAbs_Cylinder:
        return sf.Cylinder()
    if sf.GetType() not in (GeomAbs_BSplineSurface, GeomAbs_BezierSurface):
        return None
    from OCP.GeomConvert import GeomConvert_SurfToAnaSurf
    from OCP.GeomAdaptor import GeomAdaptor_Surface
    ana = GeomConvert_SurfToAnaSurf(BRep_Tool.Surface_s(TopoDS.Face(face))).ConvertToAnalytical(tol)
    if ana is None:
        return None
    ga = GeomAdaptor_Surface(ana)
    return ga.Cylinder() if ga.GetType() == GeomAbs_Cylinder else None


def gleiche_achse(zylinder, tol=0.01):
    """True, wenn alle Zylinder (gp_Cylinder) auf derselben Achse liegen. Zwei sich überlappende Bohrungen gleichen
    Ø („8“, Doppelbohrung) haben gleiche Radien, aber zwei Achsen: das ist keine Bohrung (Patrick 03.11.2026: „wirklich
    jede Kontur erkennen“, vorher eine Bohrung Ø10 und bis 3 mm neben der STEP)."""
    if not zylinder:
        return False
    a0 = zylinder[0].Axis()
    for z_ in zylinder[1:]:
        a = z_.Axis()
        if abs(abs(a.Direction().Dot(a0.Direction())) - 1) > 1e-6:
            return False
        if gp_Vec(a0.Location(), a.Location()).Crossed(_vec(a0.Direction())).Magnitude() > tol:
            return False
    return True


def _wandstaerke(aussen, innen, s_aussen, s_innen, z0):
    """Kleinster Abstand zwischen Außen- und Innenkontur. Der exakte Abstand Kontur–Kontur hängt bei gleichmittigen
    Freiformkurven (unendlich viele kürzeste Verbindungen), darum: Kandidaten über die Polygonzüge suchen und für die
    nächstgelegenen Punkte den exakten Abstand Punkt–Kontur rechnen."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    werte = []
    for von, nach, draht in ((s_aussen, s_innen, innen), (s_innen, s_aussen, aussen)):
        kand = sorted((_abstand_zug(s[0], s[1], nach), s[0], s[1]) for s in von)[:5]
        for _, x, y in kand:
            d = BRepExtrema_DistShapeShape(BRepBuilderAPI_MakeVertex(gp_Pnt(x, y, z0)).Vertex(), draht)
            if d.IsDone():
                werte.append(d.Value())
    return min(werte) if werte else 0.0


def _wand_gerade_seiten(t, form, rp, s_aussen, s_innen, mx, my, ha, hb):
    """Rechteck- und Quadratrohr mit innen enger gerundeten Ecken als außen (Supportpaket 16.12.2026, RE 150x100x8 mit
    Außenradius 20 und Innenradius 8 wurde als RE 150x100x6,3 gemessen): Der kleinste Abstand Außen–Innenkontur liegt
    dann in der Ecke (Radien nicht gleichmittig) und ist kleiner als die Wand. Sind alle Messstellen auf den geraden
    Seiten (mindestens 4) untereinander gleich, ist das die Wandstärke; der Eckabstand steht als Hinweis dabei.
    Widersprechen sich die Seiten (z. B. Wand 2 und 3), bleibt es beim kleinsten Abstand und „unsicher“. Ebenso,
    wenn die Wand irgendwo außerhalb der Ecken dünner ist (dünne Stelle zwischen den Messstellen, Codex-Review #933):
    jeder Konturpunkt beider Konturen, an dem die Wand dünner ist als an den Seiten, muss im Eckbereich liegen
    (in x und y höchstens ECKE_WANDEN × Wand vom Rand der Hülle)."""
    if form != "Rechteck" or rp:
        return
    seiten = sorted(m[3] for m in t.wand_messungen)
    if len(seiten) < 4 or seiten[-1] - seiten[0] > TOL_WAND_GLEICH or t.wandstaerke >= seiten[0] - TOL_WAND_GLEICH:
        return
    grenze, k = seiten[0] - TOL_WAND_GLEICH, ECKE_WANDEN * seiten[len(seiten) // 2]
    for von, nach in ((s_aussen, s_innen), (s_innen, s_aussen)):
        for x, y, _, _ in von:
            if (abs(x - mx) <= ha - k or abs(y - my) <= hb - k) and _abstand_zug(x, y, nach) < grenze:
                return      # dünne Stelle an einer geraden Seite: kein Eckeffekt, bleibt „unsicher“
    ecke, t.wandstaerke = t.wandstaerke, seiten[len(seiten) // 2]
    t.hinweise.append(f"Ecken innen enger gerundet als außen: in den Ecken nur {_mm(ecke)} mm, Wand an den geraden "
                      f"Seiten {_mm(t.wandstaerke)} mm (gilt als Wandstärke)")


def _lage(solid, start=None):
    """Lokales Rohrkoordinatensystem: Z = Rohrachse, Ursprung auf der Schwerlinie des Regelquerschnitts,
    X = Richtung der längeren Seite des kleinsten umschreibenden Rechtecks (Breite), Y = Höhe.
    1. grobe Achse aus den Flächennormalen, 2. zweimal nachschärfen über die Schwerpunkte von zwei weit
    auseinanderliegenden Regelquerschnitten (bei konstantem Querschnitt liegen sie auf einer achsparallelen Linie),
    3. Drehung um die Achse aus dem Querschnitt. Ergebnis: (gp_Ax3, Regelquerschnitt im neuen System).
    start: (Achse, Mitte) statt der groben Achse (Achskandidaten der Anbauteil-Trennung)."""
    achse, mitte = start or _achse_grob(solid)
    ax3 = gp_Ax3(mitte, gp_Dir(achse.X(), achse.Y(), achse.Z()))
    gruppe = []
    for _ in range(3):
        lok = _transformiere(solid, ax3)
        zmin, zmax = _z_bereich(lok)
        gruppe = _regelquerschnitt(lok, zmin, zmax)
        if len(gruppe) < 2 or gruppe[-1][0] - gruppe[0][0] < 0.2 * (zmax - zmin):
            break
        (z1, _, _, x1, y1), (z2, _, _, x2, y2) = gruppe[0], gruppe[-1]
        dx, dy = (x2 - x1) / (z2 - z1), (y2 - y1) / (z2 - z1)
        if abs(dx) < 1e-9 and abs(dy) < 1e-9:
            break
        p1 = _global(ax3, x1, y1, z1)
        g = _vec(ax3.XDirection()).Multiplied(dx).Added(_vec(ax3.YDirection()).Multiplied(dy)).Added(
            _vec(ax3.Direction()))
        ax3 = gp_Ax3(p1, gp_Dir(g.X(), g.Y(), g.Z()))
    if not gruppe:
        return ax3, []
    mitte_g = min(gruppe, key=lambda s: abs(s[0] - (gruppe[0][0] + gruppe[-1][0]) / 2))
    z, ws, _, cx, cy = mitte_g
    pts = [(s[0], s[1]) for s in _strecken(ws[0][1])]
    w = _min_rechteck(pts, kanten_lage=True)
    o = _global(ax3, cx, cy, z)
    xr = _vec(ax3.XDirection()).Multiplied(math.cos(w)).Added(_vec(ax3.YDirection()).Multiplied(math.sin(w)))
    ax3 = gp_Ax3(o, ax3.Direction(), gp_Dir(xr.X(), xr.Y(), xr.Z()))
    return ax3, gruppe


def _profilform(aussen, a, b, tol=0.05):
    """Form der Außenkontur (im ausgerichteten System, Mitte ≈ 0): Kreis = alle Punkte gleich weit von der Mitte,
    Rechteck = die vier Seiten der Hülle sind mit geraden Abschnitten belegt (Ecken dürfen gerundet sein)."""
    st = _strecken(aussen)
    xs = [s[0] for s in st]
    ys = [s[1] for s in st]
    mx, my = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    r = [math.hypot(x - mx, y - my) for x, y in zip(xs, ys)]
    if max(r) - min(r) < 2 * tol:
        return "Kreis"
    belegt = [0.0] * 4
    gesamt = 0.0
    for x1, y1, x2, y2 in st:
        lg = math.hypot(x2 - x1, y2 - y1)
        gesamt += lg
        for k, (u1, u2, grenze) in enumerate(((x1, x2, a / 2), (x1, x2, -a / 2), (y1, y2, b / 2), (y1, y2, -b / 2))):
            if abs(u1 - (mx if k < 2 else my) - grenze) < tol and abs(u2 - (mx if k < 2 else my) - grenze) < tol:
                belegt[k] += lg
    if gesamt > 0 and sum(belegt) >= 0.5 * gesamt and min(belegt[0:2]) >= 0.1 * b and min(belegt[2:4]) >= 0.1 * a:
        return "Rechteck"
    return ""


OVALFORMEN = ("Flachoval", "Halbflachoval", "Elliptisch")     # wie rohrlaser/ovalprofile.FORMEN
TOL_OVAL = 0.005        # relativ: Fläche und Umfang der Außenkontur passen so genau zur Ovalform


def _oval_flaeche_umfang(form, a, b):
    """Fläche und Umfang einer Ovalform mit Breite a ≥ Höhe b (Formeln wie rohrlaser/ovalprofile.py)."""
    if form == "Flachoval":
        return (a - b) * b + math.pi * b * b / 4, 2 * (a - b) + math.pi * b
    if form == "Halbflachoval":
        return (a - 2 * b) * b + math.pi * b * b / 2, a + (a - 2 * b) + math.pi * b
    p, q = a / 2, b / 2
    return math.pi * a * b / 4, math.pi * (3 * (p + q) - math.sqrt((3 * p + q) * (p + 3 * q)))


def _ovalform(flaeche, umfang, a, b, ia, ib, tol=TOL_OVAL):
    """Ovalform der Außenkontur (Importengine 20.11.2026, Patrick „Ovalrohre erkennen“) oder "": Fläche und Umfang
    passen auf tol zu Flachoval, Halbflachoval (a ≥ 2 b) bzw. Ellipse, und die Innenkontur ist rundum gleich viel
    kleiner (Wand oben/unten = Wand links/rechts auf 0,1 mm). Rechteck und Kreis erkennt _profilform vorher."""
    if a <= 0 or b <= 0 or a - b < 0.1 or flaeche <= 0 or umfang <= 0 or ia <= 0 or ib <= 0:
        return ""
    ia, ib = max(ia, ib), min(ia, ib)
    if abs((a - ia) - (b - ib)) > 0.2:
        return ""
    for form in OVALFORMEN:
        if form == "Halbflachoval" and a < 2 * b - 0.1:
            continue
        f, u = _oval_flaeche_umfang(form, a, b)
        if abs(flaeche - f) <= tol * f and abs(umfang - u) <= tol * u:
            return form
    return ""


ECKE_WANDEN = 3.0       # Eckbereich der Wandprüfung bei Kastenrohren: so viele Wandstärken vom Rand der Hülle
TOL_WAND_GLEICH = 0.05  # mm: Einzelmessungen der Wandstärke, die weiter auseinanderliegen, gelten als widersprüchlich
QUER_GLEICH = 1e-5      # relativ: Querschnitte (Netto-Fläche) so genau gleich gelten als der Profilquerschnitt
QUER_GRAVUR = 0.02      # relativ: so viel kleiner kann ein Querschnitt durch eine flache Gravur sein
OFFENE_PROFILE = ("U-Profil", "C-Profil", "L-Profil", "Flachstahl", "Vierkantstahl", "Rundstahl", "I-/H-Träger",
                  "T-Profil")


def _kanten_punkte(draht):
    """Je Kante die Punktfolge (x, y) des Polygonzugs (Teilung wie _strecken)."""
    out = []
    for e in _liste(draht, TopAbs_EDGE):
        c = BRepAdaptor_Curve(TopoDS.Edge(e))
        lg = _kantenlaenge(e)
        n = max(2, min(2000, int(lg / (1.0 if c.GetType() == GeomAbs_Line else 0.5)) + 1))
        u0, u1 = c.FirstParameter(), c.LastParameter()
        out.append([(q.X(), q.Y()) for q in (c.Value(u0 + (u1 - u0) * k / n) for k in range(n + 1))])
    return out


def _gerade(pts, tol=0.01):
    """True, wenn alle Punkte auf der Verbindung erster–letzter Punkt liegen (auch bei Freiformkurven)."""
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    lg = math.hypot(x2 - x1, y2 - y1)
    return lg > 0 and all(abs((x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)) / lg < tol for x, y in pts)


def _im_material(x, y, strecken):
    """Punkt im Querschnitt (Gerade nach +X schneidet die Konturen ungerade oft)."""
    n = 0
    for x1, y1, x2, y2 in strecken:
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            n += 1
    return n % 2 == 1


def _strahl(x, y, dx, dy, strecken):
    """Abstand vom Punkt in Richtung (dx, dy) bis zur nächsten Kontur (ohne den Startpunkt selbst)."""
    best = None
    for x1, y1, x2, y2 in strecken:
        ex, ey = x2 - x1, y2 - y1
        nenner = dx * ey - dy * ex
        if abs(nenner) < 1e-12:
            continue
        s = ((x1 - x) * ey - (y1 - y) * ex) / nenner
        u = ((x1 - x) * dy - (y1 - y) * dx) / nenner
        if s > 1e-4 and -1e-9 <= u <= 1 + 1e-9 and (best is None or s < best):
            best = s
    return best


def _wand_messungen(ws, kreis, z):
    """Wandstärke an mehreren Stellen des Querschnitts: senkrecht von der Außenkontur ins Material bis zur nächsten
    Kontur. Messstellen auf geraden Kanten bei 25/50/75 % (in Rundungen nicht, dort sind Außen- und Innenradius oft
    nicht gleichmittig), beim Kreis an 8 Stellen rundum. Ergebnis: Liste (z, x, y, Wert, Seite)."""
    alle = [s for w in ws for s in _strecken(w[1])]
    stellen = []
    kanten = _kanten_punkte(ws[0][1])
    if kreis:
        pts = [p for k in kanten for p in k]
        mx = (max(p[0] for p in pts) + min(p[0] for p in pts)) / 2
        my = (max(p[1] for p in pts) + min(p[1] for p in pts)) / 2
        for i in range(8):
            w = math.radians(22.5 + 45 * i)
            # Punkt der Außenkontur in dieser Richtung: Strahl von der Mitte nach außen, letzter Schnittpunkt
            d = max((s for s in (_strahl_alle(mx, my, math.cos(w), math.sin(w), alle))), default=None)
            if d:
                stellen.append((mx + d * math.cos(w), my + d * math.sin(w), -math.cos(w), -math.sin(w), "rund", None))
    else:
        for k in kanten:
            if not _gerade(k):
                continue
            (x1, y1), (x2, y2) = k[0], k[-1]
            lg = math.hypot(x2 - x1, y2 - y1)
            if lg < 3:
                continue
            nx, ny = -(y2 - y1) / lg, (x2 - x1) / lg
            for u in (0.25, 0.5, 0.75):
                px, py = x1 + u * (x2 - x1), y1 + u * (y2 - y1)
                if not _im_material(px + 0.01 * nx, py + 0.01 * ny, alle):
                    nx, ny = -nx, -ny
                seite = "x" if abs(nx) > abs(ny) else "y"
                stellen.append((px, py, nx, ny, f"{seite}{'+' if (px if seite == 'x' else py) > 0 else '-'}", lg))
    out = []
    for px, py, nx, ny, seite, lg in stellen:
        d = _strahl(px, py, nx, ny, alle)
        # eine Wand ist länger als dick: kurze Kanten (Stirnseite eines Schenkels o. ä.) messen keine Wand
        if d is not None and (lg is None or lg >= 2 * d):
            out.append((z, px, py, d, seite))
    return out


def _strahl_alle(x, y, dx, dy, strecken):
    """Alle Abstände, in denen ein Strahl die Konturen schneidet."""
    out = []
    for x1, y1, x2, y2 in strecken:
        ex, ey = x2 - x1, y2 - y1
        nenner = dx * ey - dy * ex
        if abs(nenner) < 1e-12:
            continue
        s = ((x1 - x) * ey - (y1 - y) * ex) / nenner
        u = ((x1 - x) * dy - (y1 - y) * dx) / nenner
        if s > 0 and -1e-9 <= u <= 1 + 1e-9:
            out.append(s)
    return out


def _seiten_belegung(strecken, x0, y0, x1, y1, tol=0.05):
    """Je Seite des Hüllrechtecks (links, rechts, unten, oben) die belegten Abschnitte [(von, bis)] entlang der Seite."""
    seiten = {"links": [], "rechts": [], "unten": [], "oben": []}
    for ax, ay, bx, by in strecken:
        for name, wert, koord, lauf in (("links", x0, (ax, bx), (ay, by)), ("rechts", x1, (ax, bx), (ay, by)),
                                        ("unten", y0, (ay, by), (ax, bx)), ("oben", y1, (ay, by), (ax, bx))):
            if abs(koord[0] - wert) < tol and abs(koord[1] - wert) < tol:
                seiten[name].append((min(lauf), max(lauf)))
    for name, ab in seiten.items():
        ab.sort()
        verbunden = []
        for a, b in ab:
            if verbunden and a <= verbunden[-1][1] + 0.6:
                verbunden[-1] = (verbunden[-1][0], max(verbunden[-1][1], b))
            else:
                verbunden.append((a, b))
        seiten[name] = verbunden
    return seiten


UMFANG_RECHTECK_TOL = 0.5     # mm: Zuschnitt gilt nur als Rechteck, wenn der Umfang so genau 2 (L + B) ist
LAENGSFASEN_TEXT = "Querschnitt mit Längsfasen an den Kanten: "
FASE_MIN = 2.0          # mm: kürzere Abschrägungen/Radien an den Kanten eines Vollprofils sind Walzkanten


def _laengsfasen(strecken, x0, y0, x1, y1):
    """Fasen über die ganze Länge eines Flach-/Vierkantstahls (z. B. Schneidkante einer Baggerschaufel, Patrick
    05.11.2026): je Ecke des Hüllrechtecks die nicht belegten Stücke der beiden Seiten an dieser Ecke, als
    [(längs Seite x, längs Seite y)] für Ecken mit einem Schenkel über FASE_MIN (Walzkanten mit kleinem Radius
    zählen nicht)."""
    s = _seiten_belegung(strecken, x0, y0, x1, y1)
    w, h = x1 - x0, y1 - y0
    if any(not s[n] for n in s):
        return []

    def frei(seite, anfang):
        ab = s[seite]
        lang = w if seite in ("unten", "oben") else h
        start = x0 if seite in ("unten", "oben") else y0
        return max(0.0, ab[0][0] - start) if anfang else max(0.0, start + lang - ab[-1][1])
    out = []
    for sx, sy, ax, ay in (("unten", "links", True, True), ("unten", "rechts", False, True),
                           ("oben", "links", True, False), ("oben", "rechts", False, False)):
        dx, dy = frei(sx, ax), frei(sy, ay)
        if max(dx, dy) > FASE_MIN and min(dx, dy) > 0.2:
            out.append((round(dx, 1), round(dy, 1)))
    return out


def _offenes_profil(draht, flaeche, x0, y0, x1, y1, je_seite):
    """Form eines Querschnitts mit nur einer Kontur. Ergebnis (Form, A, B, Bemerkung) oder None.
    Flachstahl/Vierkantstahl: Rechteck voll; Rundstahl: Kreis voll; L: zwei benachbarte Seiten des Hüllrechtecks voll
    belegt, die beiden anderen nur am Ende (Schenkeldicke); U: drei Seiten voll, die vierte nur an beiden Enden in
    Wanddicke; C: wie U, aber die vierte Seite an den Enden länger belegt (Abkantung)."""
    w, h = x1 - x0, y1 - y0
    st = _strecken(draht)
    if flaeche >= 0.97 * w * h:
        fasen = _laengsfasen(st, x0, y0, x1, y1) if abs(w - h) >= 0.1 else []    # Flachstahl (Skizze kann es)
        bem = (LAENGSFASEN_TEXT + ", ".join(f"{a:.0f} × {b:.0f} mm" for a, b in fasen)
               + " – Querschnitt wie in der STEP, Werkstoff/Profil prüfen") if fasen else ""
        return ("Vierkantstahl" if abs(w - h) < 0.1 else "Flachstahl"), max(w, h), min(w, h), bem
    if _profilform(draht, w, h) == "Kreis":
        if flaeche >= 0.97 * math.pi / 4 * w * h:
            return "Rundstahl", (w + h) / 2, 0.0, ""
        return None
    s = _seiten_belegung(st, x0, y0, x1, y1)
    lang = {"links": h, "rechts": h, "unten": w, "oben": w}
    voll = {n for n, ab in s.items() if len(ab) == 1 and ab[0][1] - ab[0][0] >= 0.6 * lang[n]}
    gegen = {"links": "rechts", "rechts": "links", "unten": "oben", "oben": "unten"}
    if len(voll) == 2 and not any(gegen[n] in voll for n in voll):
        rest = [n for n in s if n not in voll]
        if all(len(s[n]) == 1 and s[n][0][1] - s[n][0][0] < 0.5 * lang[n] for n in rest):
            return "L-Profil", max(w, h), min(w, h), ""
        # warmgewalzter Winkel mit ganz gerundeten Schenkelenden (Zoll-Winkel im Master Tower, Patrick 05.11.2026):
        # die Enden berühren das Hüllrechteck nur in einem Punkt; L, wenn die Fläche zur Schenkeldicke passt
        wand = [je_seite.get(k) for k in ("x", "y") if je_seite.get(k)]
        if all(len(s[n]) <= 1 and (not s[n] or s[n][0][1] - s[n][0][0] < 0.5 * lang[n]) for n in rest) and wand:
            d = sum(wand) / len(wand)
            if d < 0.4 * min(w, h) and abs(flaeche - d * (w + h - d)) <= 0.1 * flaeche:
                return "L-Profil", max(w, h), min(w, h), ""
    if len(voll) == 3:
        offen = next(n for n in s if n not in voll)
        if gegen[offen] in voll and len(s[offen]) == 2:
            # Ausdehnung der Enden von der Ecke des Hüllrechtecks aus (Außenradien an den Ecken zählen mit)
            von, bis = (y0, y1) if offen in ("links", "rechts") else (x0, x1)
            enden = [min(b - von, bis - a) for a, b in s[offen]]
            steg = lang[offen]     # Höhe = Länge der Stegseite, Breite = Flanschlänge
            breite = lang["unten" if offen in ("links", "rechts") else "links"]
            # Flanschdicke: gemessen von den Flansch-Außenseiten (quer zur offenen Seite)
            wand = je_seite.get("y" if offen in ("links", "rechts") else "x")
            if wand and all(abs(e - wand) <= max(0.2, 0.1 * wand) for e in enden):
                return "U-Profil", steg, breite, ""
            # UPN: geneigte Flansche (8 %) und Radius an der Flanschkante – das Ende berührt die offene Seite nur
            # kürzer als die Flanschdicke (Prüfsammlung Patrick 24.11.2026: UPN 120 und UPN 220 waren
            # „offenes Sonderprofil“)
            if wand and all(0.0 < e < wand for e in enden):
                return "U-Profil", steg, breite, ""
            if wand and all(e >= 1.5 * wand for e in enden):
                return "C-Profil", steg, breite, f"Abkantung {min(enden):.1f} mm"
    # I/H: zwei gegenüberliegende Seiten voll (Flansche außen), die beiden anderen an beiden Enden in Flanschdicke
    # belegt. T: eine Seite voll (Flansch), die Gegenseite einmal (Stegende), die beiden anderen einmal (Flanschkante).
    if len(voll) == 2 and all(gegen[n] in voll for n in voll):
        quer = [n for n in s if n not in voll]
        if all(len(s[n]) == 2 for n in quer):
            return _traeger(st, flaeche, x0, y0, x1, y1, "oben" in voll, "I-/H-Träger")
    if len(voll) == 1:
        f = next(iter(voll))
        quer = [n for n in s if n not in (f, gegen[f])]
        if len(s[gegen[f]]) == 1 and all(len(s[n]) == 1 for n in quer):
            return _traeger(st, flaeche, x0, y0, x1, y1, f in ("oben", "unten"), "T-Profil")
    return None


def _traeger(st, flaeche, x0, y0, x1, y1, waagerecht, form):
    """Maße eines I-/H-Trägers oder T-Profils. waagerecht: Flansche liegen waagerecht (sonst werden x und y
    getauscht). Stegdicke: waagerechter Strahl durch den Steg; Flanschdicke: senkrechter Strahl bei (b − tw) / 4
    von der Flanschkante (Messstelle der Norm, auch bei geneigten Flanschen). Ausrundung aus dem Flächenüberschuss
    gegenüber dem scharfkantigen Querschnitt. Ergebnis (Form, h, b, Bemerkung, Zusatz) oder None."""
    if not waagerecht:
        st = [(ay, ax, by, bx) for ax, ay, bx, by in st]
        x0, y0, x1, y1 = y0, x0, y1, x1
    h, b = y1 - y0, x1 - x0
    s = _seiten_belegung(st, x0, y0, x1, y1)
    if form == "T-Profil":
        oben = len(s["oben"]) == 1 and s["oben"][0][1] - s["oben"][0][0] >= 0.6 * b
        y_steg = y0 + 0.35 * h if oben else y1 - 0.35 * h
    else:
        y_steg = (y0 + y1) / 2
    def alle(x, y, dx, dy):     # Treffer an einer Teilungsstelle der Kontur nur einmal zählen
        out = []
        for d in sorted(_strahl_alle(x, y, dx, dy, st)):
            if not out or d - out[-1] > 1e-6:
                out.append(d)
        return out
    treffer = alle(x0 - 1, y_steg + 0.0137 * h, 1, 0)
    if len(treffer) != 2:
        return None
    tw = treffer[1] - treffer[0]
    xm = x0 - 1 + (treffer[0] + treffer[1]) / 2
    dicken = []
    for xs in (x0 + (b - tw) / 4, x1 - (b - tw) / 4):
        z = alle(xs + 0.0113 * b, y0 - 1, 0, 1)
        if len(z) % 2 or not z:
            return None
        dicken.append([z[k + 1] - z[k] for k in range(0, len(z), 2)])
    if form == "T-Profil":
        if any(len(d) != 1 for d in dicken):
            return None
        tf, tf2 = dicken[0][0], dicken[1][0]
        scharf = b * tf + (h - tf) * tw
        ecken = 2
    else:
        if any(len(d) != 2 for d in dicken):
            return None
        tf, tf2 = dicken[0][0], dicken[0][1]
        tf = (tf + dicken[1][0]) / 2
        tf2 = (tf2 + dicken[1][1]) / 2
        scharf = b * (tf + tf2) + (h - tf - tf2) * tw
        ecken = 4
    if tw <= 0 or tf <= 0 or tw >= b or tf + (tf2 if form != "T-Profil" else 0) >= h:
        return None
    breiten = [ab[0][1] - ab[0][0] for ab in (s["unten"], s["oben"]) if len(ab) == 1]
    symmetrisch = (abs(xm - (x0 + x1) / 2) <= 0.1 and abs(tf - tf2) <= 0.1 and
                   (form == "T-Profil" or len(breiten) == 2 and abs(breiten[0] - breiten[1]) <= 0.2))
    ueber = max(0.0, flaeche - scharf)
    r = math.sqrt(ueber / (ecken * (1 - math.pi / 4))) if ueber > 0.5 else 0.0
    zusatz = dict(stegdicke=tw, flanschdicke=max(tf, tf2) if form == "T-Profil" else (tf + tf2) / 2,
                  flansch_oben=tf2, flansch_unten=tf, symmetrisch=symmetrisch, radius=r)
    bemerkung = "" if symmetrisch else "unsymmetrisch: " + (
        f"Flansche {tf:.1f} / {tf2:.1f} mm" if abs(tf - tf2) > 0.1 else "Steg außermittig oder Flansche ungleich breit")
    return form, h, b, bemerkung, zusatz


KREIS_EXAKT = True      # G-A: Rundrohr-Abwicklung exakt über den Kreis (False = Vieleck wie bis 0.9.604)


class _Abwicklung:
    """Abwicklung der Außenkontur (konvexe Hohlprofile): Umfangswinkel und Umfangsposition eines Punkts.

    Winkel: um die Rohrachse rechtsdrehend (Daumen der rechten Hand zeigt von Ende A nach Ende B), 0° = Bezugsrichtung
    ref (Richtung im Querschnitt, siehe _bezug). Umfangsposition u: Bogenlänge auf der Außenkontur ab 0° [mm]."""

    def __init__(self, s_aussen, ref):
        xs = [s[0] for s in s_aussen] + [s[2] for s in s_aussen]
        ys = [s[1] for s in s_aussen] + [s[3] for s in s_aussen]
        self.cx, self.cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        self.ref = ref
        pts = sorted({(round(self.theta(x, y), 9), x, y) for x, y in zip(xs, ys)})
        self.th, self.s, self.xy = [], [], []
        lauf = 0.0
        for i, (th, x, y) in enumerate(pts):
            if i:
                lauf += math.hypot(x - pts[i - 1][1], y - pts[i - 1][2])
            self.th.append(th)
            self.s.append(lauf)
            self.xy.append((x, y))
        self.umfang = lauf + math.hypot(pts[0][1] - pts[-1][1], pts[0][2] - pts[-1][2])
        self.versatz = 0.0
        self.versatz = self._u_th(0.0)      # u = 0 genau bei 0°
        # Rundrohr (alle Punkte der Außenkontur auf einem Kreis): exakt u = R · θ, Umfang 2πR statt über das Vieleck
        # (bis 0,01 mm daneben, eine Bohrung genau auf 0° lag bei u = Umfang). Patrick 01.12.2026 (G-A).
        rs = [math.hypot(x - self.cx, y - self.cy) for x, y in zip(xs, ys)]
        self.r = sum(rs) / len(rs) if KREIS_EXAKT and rs and max(rs) - min(rs) <= 1e-6 * max(rs) else None
        if self.r:
            self.umfang = 2 * math.pi * self.r

    def theta(self, x, y):
        return (math.degrees(math.atan2(-(x - self.cx), y - self.cy)) - self.ref) % 360

    def u(self, x, y):
        if self.r:
            return math.radians(self.theta(x, y)) * self.r % self.umfang
        return self._u_th(self.theta(x, y))

    def _u_th(self, th):
        import bisect
        i = bisect.bisect_left(self.th, th)
        if i <= 0:
            t0, t1, s0, s1 = self.th[-1] - 360, self.th[0], self.s[-1] - self.umfang, self.s[0]
        elif i >= len(self.th):
            t0, t1, s0, s1 = self.th[-1], self.th[0] + 360, self.s[-1], self.umfang
        else:
            t0, t1, s0, s1 = self.th[i - 1], self.th[i], self.s[i - 1], self.s[i]
        return ((s0 + (s1 - s0) * (th - t0) / (t1 - t0) if t1 > t0 else s0) - self.versatz) % self.umfang

    def punkt(self, u):
        """(Winkel, x, y) des Punkts der Außenkontur an der Umfangsposition u."""
        import bisect
        if self.r:
            th = math.degrees((u % self.umfang) / self.r)
            a = math.radians(th + self.ref)
            return th, self.cx - self.r * math.sin(a), self.cy + self.r * math.cos(a)
        u = (u + self.versatz) % self.umfang
        i = min(max(bisect.bisect_right(self.s, u), 1), len(self.s) - 1)
        s0, s1 = self.s[i - 1], self.s[i]
        f = (u - s0) / (s1 - s0) if s1 > s0 else 0.0
        x = self.xy[i - 1][0] + f * (self.xy[i][0] - self.xy[i - 1][0])
        y = self.xy[i - 1][1] + f * (self.xy[i][1] - self.xy[i - 1][1])
        return self.theta(x, y), x, y


GRAVUR_TIEFE = 0.5       # mm: flachere nicht durchgehende Merkmale sind immer Gravur (Prägung), nie Sackbohrung
GRAVUR_DICKE = 0.5       # mm: so dünne eigene Körper können Schrift sein (step_gravurkoerper), ohne Flachstahl-Messung
UMRISS_PUNKTE = 300      # höchstens so viele Punkte je Umriss (sonst gröber ausgedünnt)


def _u_entrollen(uv, umfang):
    """Punkte (u, z) einer Kontur auf dem Umfang fortlaufend machen: die Naht (u = 0 = Umfang) wird in die größte
    Lücke zwischen den Umfangspositionen gelegt. Vorher galt jede Kontur, die mehr als den halben Umfang überspannt,
    als „über die 0°-Naht“: eine breite Kerbe über drei Wände (V-Ausschnitt unten, Patrick 28.10.2026) wurde dabei
    zerrissen und ihre Mitte lag auf der falschen Seite."""
    if not uv or umfang <= 0:
        return uv
    us = sorted(u % umfang for u, _ in uv)
    luecke, schnitt = us[0] + umfang - us[-1], None          # Lücke über die Naht: nichts verschieben
    for a, b in zip(us, us[1:]):
        if b - a > luecke:
            luecke, schnitt = b - a, (a + b) / 2
    return [(u % umfang + (umfang if schnitt is not None and u % umfang < schnitt else 0.0), v) for u, v in uv]


def _umriss_uv(kanten, abw, zmin, u_mitte=None):
    """Abgewickelter Umriss einer Kontur (STEP-JSON 1.12): Punkte [u, z] der Reihe nach, u = Umfangsposition
    [mm] wie bei 'u' (über die 0°-Naht hinaus fortlaufend, also auch < 0 oder > Umfang), z ab Ende A. Mehrere Züge:
    der längste, um ganze Umfänge so verschoben, dass seine Mitte bei u_mitte liegt. Ausgedünnt auf 0,05 mm (bei
    sehr vielen Punkten gröber); None, wenn sich nichts ordnen lässt."""
    seq = TopTools_HSequenceOfShape()
    for e in kanten:
        seq.Append(e)
    try:
        wires = ShapeAnalysis_FreeBounds.ConnectEdgesToWires_s(seq, 1e-3, False)
        zuege = [TopoDS.Wire(wires.Value(i)) for i in range(1, wires.Length() + 1)]
    except Exception:  # Umriss ist nur Zusatz
        return None
    if not zuege:
        return None
    w = max(zuege, key=_draht_laenge)
    pts, vorher, versatz = [], None, 0.0
    for p in _draht_punkte(w, 0.25):
        u = abw.u(p.X(), p.Y())
        if vorher is not None:
            if u + versatz - vorher > abw.umfang / 2:
                versatz -= abw.umfang
            elif vorher - (u + versatz) > abw.umfang / 2:
                versatz += abw.umfang
        vorher = u + versatz
        pts.append((vorher, p.Z() - zmin))
    if len(pts) < 3:
        return None
    mitte = (max(u for u, _ in pts) + min(u for u, _ in pts)) / 2
    k = round((u_mitte - mitte) / abw.umfang) if u_mitte is not None else -math.floor(mitte / abw.umfang)
    pts = [(u + k * abw.umfang, z) for u, z in pts]
    tol = 0.05
    um = _vereinfachen(pts, tol)
    while len(um) > UMRISS_PUNKTE and tol < 5:
        tol *= 2
        um = _vereinfachen(pts, tol)
    if len(um) < 3 and max(u for u, _ in pts) - min(u for u, _ in pts) >= abw.umfang - 0.5:
        # einmal ganz um das Rohr und gerade (umlaufende Gravur/Markierungsring, Patrick 16.11.2026): ausgedünnt wie
        # ein geschlossener Zug blieben nur zwei Punkte (kein Umriss, im 3D ein Strich) – offener Zug über den Umfang
        schritt = max(1, math.ceil(len(pts) / 120))
        um = pts[::schritt] + ([pts[-1]] if (len(pts) - 1) % schritt else [])
    return [[round(u, 2), round(z, 2)] for u, z in um]


def _bezug(ax3, profilform):
    """Bezugsrichtung 0° des Umfangswinkels im Messsystem (Grad, gleiche Zählung wie _Abwicklung.theta).
    Kastenprofile: Mitte der breiten Seite (±Y), und zwar die, die in der Datei eher nach oben (+Z) zeigt.
    Rundrohre: die in der Datei oberste Stelle (+Z der Datei quer zur Achse; liegt das Rohr senkrecht, +Y der Datei)."""
    def lokal(g):
        return (g.Dot(_vec(ax3.XDirection())), g.Dot(_vec(ax3.YDirection())))
    gx, gy = lokal(gp_Vec(0, 0, 1))
    if math.hypot(gx, gy) < 0.1:
        gx, gy = lokal(gp_Vec(0, 1, 0))
    if profilform == "Rundrohr":
        return math.degrees(math.atan2(-gx, gy))
    return 0.0 if gy >= 0 else 180.0


def _punkte_kanten(kanten, schritt=0.5):
    out = []
    for e in kanten:
        c = BRepAdaptor_Curve(TopoDS.Edge(e))
        n = max(4, min(400, int(GCPnts_AbscissaPoint.Length_s(c) / schritt) + 1))   # nur Stützstellenzahl
        u0, u1 = c.FirstParameter(), c.LastParameter()
        out += [c.Value(u0 + (u1 - u0) * k / n) for k in range(n + 1)]
    return out


HUELLE_GLEICH = 0.005   # Rechteck in Neigungsrichtung höchstens 0,5 % größer als das kleinste: gleichwertig (AA-16)


def _rechteck_flaeche(xy, w):
    c, s_ = math.cos(w), math.sin(w)
    us = [x * c + y * s_ for x, y in xy]
    vs = [-x * s_ + y * c for x, y in xy]
    return (max(us) - min(us)) * (max(vs) - min(vs))


def _neigung_xy(punkte):
    """Steigung (gx, gy) der Ausgleichsebene z = gx·x + gy·y + c durch die Punkte (0, 0 ohne Neigung)."""
    n = len(punkte)
    mx = sum(p.X() for p in punkte) / n
    my = sum(p.Y() for p in punkte) / n
    mz = sum(p.Z() for p in punkte) / n
    sxx = sum((p.X() - mx) ** 2 for p in punkte)
    syy = sum((p.Y() - my) ** 2 for p in punkte)
    sxy = sum((p.X() - mx) * (p.Y() - my) for p in punkte)
    szx = sum((p.Z() - mz) * (p.X() - mx) for p in punkte)
    szy = sum((p.Z() - mz) * (p.Y() - my) for p in punkte)
    det = sxx * syy - sxy * sxy
    if abs(det) <= 1e-9:
        return 0.0, 0.0
    return (szx * syy - szy * sxy) / det, (szy * sxx - szx * sxy) / det


def _ende_huellmass(punkte):
    """Hüllmaß eines Anfangs- oder Endschnitts für die Konturklasse [mm]: größere Seite des kleinsten Rechtecks um die
    Schnittkontur in ihrer Ebene. Querschnitt in XY (kleinstes umschreibendes Rechteck mit den Seiten s, t), Neigung
    der Schnittebene aus der Ausgleichsebene z = a·s + b·t + c; die Seiten werden um √(1 + a²) bzw. √(1 + b²)
    länger. Gerader Schnitt QR 40x40 = 40, RR 42,4 = 42,4, Gehrung 45° über die 60er Seite eines RE 60x40 = 84,9.
    Hat das Rechteck in Richtung der Neigung (fast) dieselbe Fläche wie das kleinste (Kreis, Quadrat), liegt es in
    Richtung der Neigung (AA-16, Algorithmus 2.0 Paket 3: vorher hing die Lage bei Rundrohr-Gehrungen von der
    Punktverteilung ab, E04 RR 42,4 Gehrung 45° 58,92 statt 42,4 · √2 = 59,96)."""
    if len(punkte) < 3:
        return None
    xy = [(p.X(), p.Y()) for p in punkte]
    w = _min_rechteck(xy)
    gx, gy = _neigung_xy(punkte)
    if math.hypot(gx, gy) > 1e-6:
        w_n = math.atan2(gy, gx)
        if _rechteck_flaeche(xy, w_n) <= _rechteck_flaeche(xy, w) * (1 + HUELLE_GLEICH):
            w = w_n
    c, s_ = math.cos(w), math.sin(w)
    q = [(p.X() * c + p.Y() * s_, -p.X() * s_ + p.Y() * c, p.Z()) for p in punkte]
    n = len(q)
    ms, mt, mz = (sum(x[i] for x in q) / n for i in range(3))
    sss = sum((x[0] - ms) ** 2 for x in q)
    stt = sum((x[1] - mt) ** 2 for x in q)
    sst = sum((x[0] - ms) * (x[1] - mt) for x in q)
    szs = sum((x[2] - mz) * (x[0] - ms) for x in q)
    szt = sum((x[2] - mz) * (x[1] - mt) for x in q)
    det = sss * stt - sst * sst
    a, b = ((szs * stt - szt * sst) / det, (szt * sss - szs * sst) / det) if abs(det) > 1e-9 else (0.0, 0.0)
    ds = max(x[0] for x in q) - min(x[0] for x in q)
    dt = max(x[1] for x in q) - min(x[1] for x in q)
    return round(max(ds * math.sqrt(1 + a * a), dt * math.sqrt(1 + b * b)), 2)


ENDE_EBEN_TOL = 0.05     # mm: Kantenpunkte eines ebenen Endes liegen höchstens so weit neben der Ausgleichsebene
KLASSE_FORM = {"gerade": 0, "Gehrung": 1, "Schrägschnitt zweiachsig": 1, "komplex": 2}
KLASSE_TEXT = ("gerade", "eben schräg", "komplex")


def _ende_lage(punkte):
    """(Tiefe, Abweichung) eines Endes aus den Punkten seiner Schnittkanten (Rohrsystem, Z = Achse) [mm]: Tiefe =
    Ausdehnung längs der Achse (0 = gerader Schnitt), Abweichung = größter Abstand längs der Achse von der
    Ausgleichsebene z = a·x + b·y + c (0 = eben)."""
    if len(punkte) < 3:
        return None, None
    q = [(p.X(), p.Y(), p.Z()) for p in punkte]
    n = len(q)
    mx, my, mz = (sum(x[i] for x in q) / n for i in range(3))
    sxx = sum((x[0] - mx) ** 2 for x in q)
    syy = sum((x[1] - my) ** 2 for x in q)
    sxy = sum((x[0] - mx) * (x[1] - my) for x in q)
    szx = sum((x[2] - mz) * (x[0] - mx) for x in q)
    szy = sum((x[2] - mz) * (x[1] - my) for x in q)
    det = sxx * syy - sxy * sxy
    a, b = ((szx * syy - szy * sxy) / det, (szy * sxx - szx * sxy) / det) if abs(det) > 1e-9 else (0.0, 0.0)
    abw = max(abs(x[2] - mz - a * (x[0] - mx) - b * (x[1] - my)) for x in q)
    zs = [x[2] for x in q]
    return round(max(zs) - min(zs), 3), round(abw, 3)


def _ende_kanten_offen(kanten):
    """(offene Punkte, doppelte Kanten) der Schnittkanten eines Endes: an jedem Punkt einer geschlossenen Endkontur
    treffen sich zwei (oder eine gerade Zahl) Kanten; dieselbe Kante zweimal = doppeltes Segment."""
    km = TopTools_IndexedMapOfShape()
    doppelt = 0
    grad = {}
    vmap = TopTools_IndexedMapOfShape()
    for e in kanten:
        if km.Contains(e):
            doppelt += 1
            continue
        km.Add(e)
        kante = TopoDS.Edge(e)
        if BRep_Tool.Degenerated_s(kante):
            continue
        for v in (TopExp.FirstVertex_s(kante), TopExp.LastVertex_s(kante)):
            i = vmap.Add(v)
            grad[i] = grad.get(i, 0) + 1
    return sum(1 for g_ in grad.values() if g_ % 2), doppelt


ENDART_KNOTEN = "Knoten"      # Endart eines Endes an zwei Rohren (Y-/K-Knoten), nur Anzeige (Phase 2 H3, F5)
ENDE_STRAHL_SCHRITT = 0.5     # mm: Abstand der Prüfstrahlen längs der Außenkontur (AA-11, Phase 2 H3)
ENDE_STRAHLEN_MIN, ENDE_STRAHLEN_MAX = 360, 2000
ENDE_STRAHL_TOL = 0.02        # mm: so nah muss jeder erste Treffer an der gemessenen Endkontur liegen
ENDE_STRAHL_INNEN = 0.001     # mm: Strahl so weit unter der Außenhaut (auf ihr wäre der Schnitt mit der Wand entartet)
ENDE_STREIFEND = 0.01         # mm: wandert der Treffer bei doppelter Strahltiefe weiter, streift die Fläche die Wand
ENDE_STREIFEND_ANTEIL = 0.1   # höchstens so viele Strahlen dürfen streifend (nicht nachmessbar) sein


def _kanten_strecken(kanten, pfeil=1e-4):
    """Kanten als Strecken [(x0, y0, z0, x1, y1, z1)] je Kante (keine Strecke über zwei Kanten hinweg), Sehnenfehler
    höchstens pfeil [mm]. Nach der Durchbiegung geteilt, nicht gleichmäßig im Parameter: an der Spitze eines Sattels
    läuft der Parameter einer B-Spline-Kante oft schnell, gleiche Parameterschritte lagen dort bis 0,04 mm daneben."""
    from OCP.GCPnts import GCPnts_QuasiUniformDeflection
    out = []
    for e in kanten:
        c = BRepAdaptor_Curve(TopoDS.Edge(e))
        d = GCPnts_QuasiUniformDeflection(c, pfeil)
        if d.IsDone() and d.NbPoints() >= 2:
            p = [d.Value(k) for k in range(1, d.NbPoints() + 1)]
        else:
            u0, u1 = c.FirstParameter(), c.LastParameter()
            p = [c.Value(u0 + (u1 - u0) * k / 400) for k in range(401)]
        out += [(a.X(), a.Y(), a.Z(), b.X(), b.Y(), b.Z()) for a, b in zip(p, p[1:])]
    return out


def _abstand_strecken(q, strecken):
    """Kleinster Abstand des Punkts q (x, y, z) von den Strecken [mm]."""
    best = math.inf
    qx, qy, qz = q
    for x0, y0, z0, x1, y1, z1 in strecken:
        dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
        ll = dx * dx + dy * dy + dz * dz
        f = 0.0 if ll <= 0 else min(max(((qx - x0) * dx + (qy - y0) * dy + (qz - z0) * dz) / ll, 0.0), 1.0)
        a = (x0 + f * dx - qx) ** 2 + (y0 + f * dy - qy) ** 2 + (z0 + f * dz - qz) ** 2
        if a < best:
            best = a
    return math.sqrt(best)


def _aussen_xy(abw, u):
    """Punkt (x, y) der Außenkontur an der Umfangsposition u wie _Abwicklung.punkt, aber auch auf dem schließenden
    Stück zwischen dem letzten und dem ersten Stützpunkt auf der Kontur (punkt verlängert dort das vorletzte Stück
    über den letzten Stützpunkt hinaus; für die Strahlprüfung muss der Punkt auf der Wand liegen)."""
    if abw.r:
        return abw.punkt(u)[1:]
    import bisect
    u = (u + abw.versatz) % abw.umfang
    if u >= abw.s[-1]:
        (x0, y0), (x1, y1), s0, s1 = abw.xy[-1], abw.xy[0], abw.s[-1], abw.umfang
    else:
        i = min(max(bisect.bisect_right(abw.s, u), 1), len(abw.s) - 1)
        (x0, y0), (x1, y1), s0, s1 = abw.xy[i - 1], abw.xy[i], abw.s[i - 1], abw.s[i]
    f = (u - s0) / (s1 - s0) if s1 > s0 else 0.0
    return x0 + f * (x1 - x0), y0 + f * (y1 - y0)


def _konvex(xy, tol=1e-4):
    """Ist der geschlossene Polygonzug [(x, y)] konvex? Fläche gegen die Fläche der konvexen Hülle (höchstens tol
    relativ kleiner): robust gegen doppelte Punkte und winzige Rücksprünge am Übergang Gerade/Bogen."""
    if len(xy) < 3:
        return False

    def flaeche(p):
        return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(p, p[1:] + p[:1]))) / 2

    pts = sorted(set(xy))

    def kreuz(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    unten, oben = [], []
    for q in pts:
        while len(unten) >= 2 and kreuz(unten[-2], unten[-1], q) <= 0:
            unten.pop()
        unten.append(q)
    for q in reversed(pts):
        while len(oben) >= 2 and kreuz(oben[-2], oben[-1], q) <= 0:
            oben.pop()
        oben.append(q)
    huelle = flaeche(unten[:-1] + oben[:-1])
    return huelle > 0 and flaeche(list(xy)) >= (1 - tol) * huelle


def ende_schnittflaeche(koerper, kanten, abw, zmin, zmax, ende, schnitt=None):
    """Unabhängige Prüfung eines komplexen Endes gegen die echte Schnittfläche der STEP (AA-11, Phase 2 H3): längs
    der Außenkontur alle ENDE_STRAHL_SCHRITT mm ein Strahl parallel zur Rohrachse knapp unter der Außenhaut, von
    außen auf das Ende zu. Der erste Treffer mit dem Körper ist die Schnittkante an dieser Stelle; sie muss auf der
    gemessenen Endkontur (kanten) liegen. dict(strahlen, treffer, streifend, max_abw [mm], ok): ok = jeder Strahl
    trifft, höchstens ENDE_STREIFEND_ANTEIL streifen die Schnittfläche (nicht nachmessbar) und jeder übrige Treffer
    liegt höchstens ENDE_STRAHL_TOL neben der Endkontur. Ändert keine Maße, nur die Sicherheit.
    schnitt: schon geladener IntCurvesFace_ShapeIntersector des Körpers (für beide Enden einmal laden)."""
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Lin
    if not _konvex(abw.xy):
        # Sonderprofil mit einspringenden Stellen: die Außenkontur der Abwicklung ist nach dem Winkel um die Mitte
        # geordnet und dort kein Umlauf der Wand; ohne gültige Strahllage keine Bestätigung (bleibt wahrscheinlich)
        return dict(strahlen=0, treffer=0, streifend=0, max_abw=None, ok=False, grund="Profil nicht konvex")
    if schnitt is None:
        schnitt = IntCurvesFace_ShapeIntersector()
        schnitt.Load(koerper, 1e-4)
    strecken = _kanten_strecken(kanten)
    n = int(min(max(abw.umfang / ENDE_STRAHL_SCHRITT, ENDE_STRAHLEN_MIN), ENDE_STRAHLEN_MAX))
    start, richtung = (zmin - 1.0, 1.0) if ende == "A" else (zmax + 1.0, -1.0)
    weg = zmax - zmin + 2.0
    treffer, max_abw = 0, 0.0
    xy = abw.xy
    links = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(xy, xy[1:] + xy[:1])) > 0    # Umlauf gegen Uhrzeiger

    def strahl(u, tiefe=ENDE_STRAHL_INNEN):
        # nach innen = senkrecht zur Außenkontur (nicht zur Mitte: bei Sonderprofilen mit einspringenden Stellen
        # läge der Strahl sonst außerhalb der Wand)
        x, y = _aussen_xy(abw, u)
        (xa, ya), (xb, yb) = _aussen_xy(abw, u - 0.05), _aussen_xy(abw, u + 0.05)
        dx, dy = (-(yb - ya), xb - xa) if links else (yb - ya, -(xb - xa))
        dl = math.hypot(dx, dy) or 1.0
        px, py = x + dx / dl * tiefe, y + dy / dl * tiefe
        schnitt.PerformNearest(gp_Lin(gp_Pnt(px, py, start), gp_Dir(0, 0, richtung)), 0.0, weg)
        return schnitt.Pnt(1) if schnitt.IsDone() and schnitt.NbPnt() > 0 else None

    teilung = abw.umfang / n
    streifend = 0
    for i in range(n):
        # halbe Teilung versetzt (nicht genau auf Ecken/Nähten); streift der Strahl eine Spitze der Schnittkante
        # (z. B. wo sich die Sättel eines Y-Knotens treffen), ein Viertel daneben noch einmal
        for f in (0.5, 0.25, 0.75):
            q = strahl((i + f) * teilung)
            if q is not None:
                break
        if q is None:
            continue
        treffer += 1
        # Läuft die Schnittfläche hier fast tangential zur Wand (Fischmaul gleicher Durchmesser an der Spitze),
        # hängt der Treffer an der Strahltiefe: ein zweiter Strahl doppelt so tief wandert dann mehr als
        # ENDE_STREIFEND längs der Achse. Solche Stellen kann ein achsparalleler Strahl nicht nachmessen.
        q2 = strahl((i + f) * teilung, 2 * ENDE_STRAHL_INNEN)
        if q2 is not None and abs(q2.Z() - q.Z()) > ENDE_STREIFEND:
            streifend += 1
            continue
        max_abw = max(max_abw, _abstand_strecken((q.X(), q.Y(), q.Z()), strecken))
    return dict(strahlen=n, treffer=treffer, streifend=streifend, max_abw=round(max_abw, 4),
                ok=treffer == n and streifend <= ENDE_STREIFEND_ANTEIL * n and max_abw <= ENDE_STRAHL_TOL)


def ende_pruefen(e, kanten, klasse_topologie, flaeche=None):
    """Prüfwerte eines Endes (Auftrag STEP-Enden, PR B): dict(klasse, einfach, tiefe, abweichung_ebene, vertrauen,
    gruende). Unabhängige Kriterien: Form der Messung (Schnittflächen), Klasse aus der Topologie (ende_a_wertung),
    Lage der Schnittkanten (Ausgleichsebene) und geschlossene Kontur ohne doppelte Segmente. flaeche: Ergebnis von
    ende_schnittflaeche (komplexe Enden): bestätigt sie die Endkontur an jeder Stelle, ist ein komplexes Ende
    „sicher“ statt „wahrscheinlich“ (AA-11, Phase 2 H3); sonst bleibt es „wahrscheinlich“ (keine neue Warnung)."""
    form = e.get("form")
    klasse = KLASSE_FORM.get(form)
    tiefe, abw = _ende_lage(_punkte_kanten(kanten)) if kanten else (None, None)
    offen, doppelt = _ende_kanten_offen(kanten) if kanten else (0, 0)
    gruende = []
    if klasse is None:
        gruende.append("Endform nicht erkannt")
    if offen:
        gruende.append(f"Endkontur offen ({offen} offene Punkte)")
    if doppelt:
        gruende.append(f"{doppelt} doppelte Schnittsegmente")
    if not e.get("fase") and not e.get("aufgebohrt") and klasse is not None:
        # nur die gefährliche Richtung: Flächen am Ende aufwändiger als die Messung (Kontur könnte fehlen). Misst die
        # Messung mehr (z. B. Anbauteil, Stufe am Ende), schneidet sie trotzdem genau nach der STEP (29.11.2026).
        if klasse_topologie is not None and klasse_topologie > klasse:
            gruende.append(f"Flächen am Ende: {KLASSE_TEXT[klasse_topologie]}, Messung: {KLASSE_TEXT[klasse]}")
        if klasse < 2 and abw is not None and abw > ENDE_EBEN_TOL:
            gruende.append(f"Schnittkante {abw:.2f} mm neben der Schnittebene")
    bestaetigt = klasse == 2 and bool((flaeche or {}).get("ok"))
    vertrauen = "unsicher" if gruende else "wahrscheinlich" if klasse == 2 and not bestaetigt else "sicher"
    out = dict(klasse=KLASSE_TEXT[klasse] if klasse is not None else None, einfach=klasse is not None and klasse < 2,
               tiefe=tiefe, abweichung_ebene=abw, vertrauen=vertrauen, gruende=gruende)
    if flaeche is not None:
        out["schnittflaeche"] = flaeche
    return out


def _enden_sicherheit(t, kopf):
    """Erkennungssicherheit „enden“ (schlechteste beider Enden) und ein Hinweis je unsicherem Ende (Prüfstatus prüfen:
    Warnung statt stiller Annahme)."""
    stufen = [e_["pruefung"].get("vertrauen") for e_ in kopf if e_.get("pruefung")]
    if stufen:
        t.sicherheit["enden"] = next((s_ for s_ in ("unsicher", "wahrscheinlich") if s_ in stufen), "sicher")
    for e_ in kopf:
        if (e_.get("pruefung") or {}).get("vertrauen") == "unsicher":
            t.hinweise.append(f"{e_['art']}: Endkontur unsicher ({'; '.join(e_['pruefung']['gruende'])}), bitte prüfen")


def _form_2d(uv, tol=0.05):
    """Form einer abgewickelten Kontur: ('Kreis', Ø) / ('Langloch', L, B) / ('Rechteck', L, B) / ('Ausschnitt', L, B),
    dazu Mittelpunkt (u, v) und Drehwinkel der Längsrichtung gegen die Rohrachse [Grad]."""
    w = _min_rechteck(uv)
    c, s = math.cos(w), math.sin(w)
    p = [(x * c + y * s, -x * s + y * c) for x, y in uv]
    p0, p1 = min(q[0] for q in p), max(q[0] for q in p)
    q0, q1 = min(q[1] for q in p), max(q[1] for q in p)
    lg, br = p1 - p0, q1 - q0
    mp, mq = (p0 + p1) / 2, (q0 + q1) / 2
    mitte = (mp * c - mq * s, mp * s + mq * c)
    lage = math.degrees(w) % 180          # 0° = Längsrichtung der Kontur quer zur Rohrachse (entlang u)
    rel = [(a - mp, b - mq) for a, b in p]
    r = [math.hypot(a, b) for a, b in rel]
    if max(r) - min(r) < 2 * tol:
        return ("Kreis", (max(r) + min(r)), 0.0), mitte, lage
    if lg > br + tol:
        h = (lg - br) / 2
        if all(abs(math.hypot(max(abs(a) - h, 0), b) - br / 2) < tol for a, b in rel):
            return ("Langloch", lg, br), mitte, lage
    auf_seite = sum(1 for a, b in rel if abs(abs(a) - lg / 2) < tol or abs(abs(b) - br / 2) < tol)
    if auf_seite >= 0.6 * len(rel):
        return ("Rechteck", lg, br), mitte, lage
    return ("Ausschnitt", lg, br), mitte, lage


def _ebene(face, tol=1e-4):
    """Ebene (gp_Pln) einer Fläche oder None, auch bei ebenen Freiformflächen."""
    from OCP.GeomLib import GeomLib_IsPlanarSurface
    sf = BRepAdaptor_Surface(TopoDS.Face(face))
    if sf.GetType() == GeomAbs_Plane:
        return sf.Plane()
    pr = GeomLib_IsPlanarSurface(BRep_Tool.Surface_s(TopoDS.Face(face)), tol)
    return pr.Plan() if pr.IsPlanar() else None


FASE_HINWEIS = "Fase erkannt"
AUFGEBOHRT_HINWEIS = "innen aufgebohrt, die Bohrung wird nicht gelasert"
ZWEI_ROHRE_HINWEIS = "Ende an zwei Rohren (Y-/K-Knoten), Schnitt wie in der STEP"
AUFBOHRUNG_TIEFE = 2.0      # Aufbohrung am Ende höchstens 2 × Bohrungs-Ø tief (vgl. step_drehfraes, Supportpaket 14.12.2026)
LESER_HINWEIS = "STEP-Leser meldet"
# Meldungen des STEP-Lesers ohne Folgen für die Form: Creo schreibt die Winkeleinheit DEGREE mit NAMED_UNIT(*) ohne
# Dimensionsangabe; OpenCascade meldet das als Fehler, liest Einheiten und Körper aber richtig (Supportpaket
# 11.12.2026, L-0906-839-07-7: „Parameter n0.1 (dimensions) not an Entity“ an jedem Körper)
LESER_HARMLOS = ("(dimensions) not an Entity",)


def leser_harmlos(meldung):
    """True für eine Lesermeldung, die nichts an Einheit oder Form ändert (LESER_HARMLOS)."""
    return any(h in meldung for h in LESER_HARMLOS)
FASE_TIEFE = 25.0   # mm: so weit darf die Außenkante einer Fase höchstens vom Ende entfernt liegen



def _z_von_bis(formen):
    bb = Bnd_Box()
    for x in formen:
        BRepBndLib.AddOptimal_s(x, bb, False, False)
    return bb.CornerMin().Z(), bb.CornerMax().Z()


def _merkmale_je_ende_trennen(merkmale, konturzuege, faces, zmin, zmax, tol):
    """Ein Merkmal, dessen Schnittkanten an beiden Enden liegen, in je ein Merkmal je Ende (und Rest) teilen.
    Supportpaket 25.11.2026 (Transportschiene aus SolidWorks): Die Aussparungen an beiden Enden sind genau so breit wie
    das Rohr innen, ihre Seitenwände liegen in der Ebene der inneren Seitenwände. Eine durchgehende Fläche verband so
    beide Enden zu einem Merkmal, alles zählte als Ende A (1273 mm) und Ende B blieb leer (0 mm). Konturzüge werden je
    Ende zugeordnet, Flächen nach ihrer Lage (über beide Enden reichende Flächen zu beiden)."""
    for schl, m in list(merkmale.items()):
        if not m.get("durch") or not m["kanten"]:
            continue
        z0, z1 = _z_von_bis(m["kanten"])
        if not (z0 - zmin < tol and zmax - z1 < tol and zmax - zmin > 2 * tol):
            continue
        gruppen = {"A": [], "B": [], "K": []}
        for zug in konturzuege(m["kanten"]):
            g0, g1 = _z_von_bis(zug)
            a, b = g0 - zmin < tol, zmax - g1 < tol
            if a and b:
                gruppen = None      # ein Zug über die ganze Länge: nicht teilbar, wie bisher
                break
            gruppen["A" if a else "B" if b else "K"].append(zug)
        if not gruppen or not gruppen["A"] or not gruppen["B"]:
            continue
        bereiche = {g: _z_von_bis([e for zug in zuege for e in zug]) for g, zuege in gruppen.items() if zuege}
        del merkmale[schl]
        flaechen = {g: [] for g in bereiche}
        for f in m["faces"]:
            f0, f1 = _z_von_bis([faces.FindKey(f)])
            treffer = [g for g, (g0, g1) in bereiche.items() if f1 >= g0 - tol and f0 <= g1 + tol]
            for g in treffer or [next(iter(bereiche))]:
                flaechen[g].append(f)
        for g, zuege in gruppen.items():
            if zuege:
                merkmale[(schl, g)] = dict(m, faces=flaechen[g], kanten=[e for zug in zuege for e in zug])

BERUEHR_TOL = 1e-3       # mm: Achsabstand zweier Bohrungen gleichen Ø ab Ø − Toleranz gilt als „berühren sich“


def _beruehrende_bohrungen_trennen(merkmale, faces):
    """Zwei (oder mehr) Bohrungen gleichen Ø, die sich genau berühren (Achsabstand = Ø, Plan 24.12.2026 Paket 3.3),
    teilen sich in der STEP einen Punkt bzw. eine Linie durch die Wand und kamen als ein Merkmal: eine Sonderkontur
    in Form einer „8“. Der Laser schneidet zwei Kreise (zwei Einstiche); hier je Achse ein eigenes Merkmal mit seinen
    Flächen und Kanten (Kante zu der Achse, auf deren Zylinder ihre Mitte liegt). Überlappende Bohrungen (Achsabstand
    unter Ø − Toleranz) bleiben eine Kontur wie bisher."""
    for schl, m in list(merkmale.items()):
        if not m.get("durch") or not m["kanten"] or len(m["faces"]) < 2:
            continue
        achsen = []                 # [(gp_Cylinder, [Flächen])]
        for f in m["faces"]:
            z_ = _zylinder(faces.FindKey(f))
            if z_ is None or abs(z_.Axis().Direction().Z()) > 0.99:
                achsen = None
                break
            for a in achsen:
                if gleiche_achse([a[0], z_]) and abs(a[0].Radius() - z_.Radius()) < 1e-3:
                    a[1].append(f)
                    break
            else:
                achsen.append((z_, [f]))
        if not achsen or len(achsen) < 2 or len({round(a[0].Radius(), 3) for a in achsen}) > 1:
            continue
        r = achsen[0][0].Radius()
        d0 = achsen[0][0].Axis().Direction()
        if any(abs(abs(a[0].Axis().Direction().Dot(d0)) - 1) > 1e-6 for a in achsen):
            continue

        def abstand(z_, p):
            return gp_Vec(z_.Axis().Location(), p).Crossed(_vec(z_.Axis().Direction())).Magnitude()
        if any(abstand(a[0], b[0].Axis().Location()) < 2 * r - BERUEHR_TOL for i, a in enumerate(achsen)
               for b in achsen[i + 1:]):
            continue                # überlappend: eine Kontur
        kanten = [[] for _ in achsen]
        for e in m["kanten"]:
            c = BRepAdaptor_Curve(TopoDS.Edge(e))
            p = c.Value((c.FirstParameter() + c.LastParameter()) / 2)
            treffer = [i for i, a in enumerate(achsen) if abs(abstand(a[0], p) - r) < 0.05]
            if len(treffer) != 1:
                kanten = None
                break
            kanten[treffer[0]].append(e)
        if not kanten or not all(kanten):
            continue
        del merkmale[schl]
        for i, (a, fl) in enumerate(achsen):
            merkmale[(schl, "B", i)] = dict(m, faces=fl, kanten=kanten[i])


def _profil_mit_loch(ws, tr, hoehe):
    """Volles Hohlprofil für _null_schnitte in einem Zug: Außenkontur als Fläche, Innenkonturen als Löcher, einmal
    über die Länge gezogen. Ersetzt Außenkörper minus Innenkörper: diese Differenz brauchte bei Ecken aus
    Linienzügen mit 1000 Punkten (Schnitt durch nicht analytische Eckflächen) über eine halbe Stunde je Teil
    (ZNG_10186133, 30.11.2026). Geprüft wird das Volumen (außen minus innen); passt es nicht, None (dann der alte
    Weg)."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    try:
        draehte = [TopoDS.Wire(BRepBuilderAPI_Transform(w[1], tr, True).Shape()) for w in ws]
        einzeln = []
        for d in draehte:
            mf = BRepBuilderAPI_MakeFace(d, True)
            if not mf.IsDone():
                return None
            einzeln.append(_flaeche(mf.Face()))
        soll = einzeln[0] - sum(einzeln[1:])
        for umgekehrt in (True, False):
            mf = BRepBuilderAPI_MakeFace(draehte[0], True)
            for d in draehte[1:]:
                mf.Add(TopoDS.Wire(d.Reversed()) if umgekehrt else d)
            if not mf.IsDone():
                continue
            if soll > 0 and abs(_flaeche(mf.Face()) - soll) <= 1e-4 * einzeln[0]:
                return BRepPrimAPI_MakePrism(mf.Face(), gp_Vec(0, 0, hoehe)).Shape()
    except Exception:  # noqa: BLE001 – dann der alte Weg über die Differenz
        return None
    return None


NULL_AUFMASS = 0.1      # mm: Schnitt genau in der Ebene einer Innenwand („auf 0“) so weit vor der Wand messen (0 = aus,
#                         nur Hinweis); Einstellung step_null_aufmass (Patrick 25.11.2026, Transportschiene)
NULL_HINWEIS = "Schnitt auf 0"
NULL_RAND = 5.0         # mm: so weit um die Stelle herum wird die Schicht angesetzt (Radien an den Ecken der Ausklinkung)


def _null_schnitte(lok, ws, zmin, zmax, aufmass):
    """Schnitte, die genau in der Ebene einer ebenen Innenwand des Hohlprofils enden („auf 0“ geschnitten, z. B. eine
    Ausklinkung bis auf die Innenseite der Gegenwand; Kunde zeichnet so, Patrick gibt 0,1 mm Aufmaß). Erkennung: eine
    ebene Fläche des Teils liegt in der Ebene einer geraden Innenkontur des Querschnitts, und direkt vor ihr (entlang
    ihrer Normalen) stünde im vollen Profil Wandmaterial. Rückgabe (lok, Anzahl): mit aufmass > 0 ist dort eine
    Schicht von aufmass Dicke Profilmaterial wieder angesetzt (der Schnitt liegt um aufmass vor der Wand), sonst lok
    unverändert. Scheitert OpenCascade, bleibt lok, wie es ist."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.TopAbs import TopAbs_REVERSED
    ebenen = []
    for w in ws[1:]:
        for e in _liste(w[1], TopAbs_EDGE):
            c = BRepAdaptor_Curve(TopoDS.Edge(e))
            if c.GetType() != GeomAbs_Line:
                continue
            a, b = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
            lg = math.hypot(b.X() - a.X(), b.Y() - a.Y())
            if lg < 1.0:
                continue
            nx, ny = -(b.Y() - a.Y()) / lg, (b.X() - a.X()) / lg
            ebenen.append((nx, ny, nx * a.X() + ny * a.Y()))
    if not ebenen:
        return lok, 0
    kandidaten = []
    for f in _liste(lok, TopAbs_FACE):
        pl = _ebene(f)
        if pl is None:
            continue
        d, o = pl.Axis().Direction(), pl.Location()
        if abs(d.Z()) > TOL_PARALLEL:
            continue
        for nx, ny, k in ebenen:
            if abs(abs(d.X() * nx + d.Y() * ny) - 1) < TOL_PARALLEL and abs(nx * o.X() + ny * o.Y() - k) < 1e-3:
                v = (d.X(), d.Y(), d.Z()) if f.Orientation() != TopAbs_REVERSED else (-d.X(), -d.Y(), -d.Z())
                kandidaten.append((TopoDS.Face(f), v))
                break
    if not kandidaten:
        return lok, 0
    # volles Profil über die Länge (Querschnitt der Messlage, aus z0 nach zmin geschoben)
    tr = gp_Trsf()
    z0 = BRep_Tool.Pnt_s(TopoDS.Vertex(_liste(ws[0][1], TopAbs_VERTEX)[0])).Z()
    tr.SetTranslation(gp_Vec(0, 0, zmin - z0))

    def huelle(draht):
        mf = BRepBuilderAPI_MakeFace(TopoDS.Wire(BRepBuilderAPI_Transform(draht, tr, True).Shape()), True)
        return BRepPrimAPI_MakePrism(mf.Face(), gp_Vec(0, 0, zmax - zmin)).Shape() if mf.IsDone() else None

    profil = _profil_mit_loch(ws, tr, zmax - zmin)      # ohne Boolesche Rechnung (Tempo, 30.11.2026)
    if profil is None:
        profil = huelle(ws[0][1])
        for w in ws[1:]:
            h = huelle(w[1])
            if profil is None or h is None:
                return lok, 0
            profil = _boolesch("cut", profil, h)
    if profil is None:
        return lok, 0
    schichten = []
    probe = max(aufmass, 0.05)
    # vor der Fläche muss weggeschnittenes Profil liegen (nicht Material des Teils selbst: RP-Profile liegen am
    # Anschlag doppelt, ein Profil mit Längsschlitz hat Flächen in der Ebene der Innenwand)
    weg = _boolesch("cut", profil, lok)
    if weg is None or _volumen(weg) < 1e-6:
        return lok, 0
    from OCP.ElSLib import ElSLib
    treffer = []
    for f, v in kandidaten:
        prisma = BRepPrimAPI_MakePrism(f, gp_Vec(*(x * probe for x in v))).Shape()
        st = _boolesch("common", prisma, weg)
        if st is not None and _volumen(st) > max(1e-6, 1e-4 * _flaeche(f) * probe):
            treffer.append((f, v, st))
    if not treffer or aufmass <= 0:
        return lok, len(treffer)
    # Schicht: die ganze Ebene um die Stelle herum (auch der Radius, mit dem der Schnitt tangential aus der Ebene
    # läuft, wie Patrick die Fläche im CAD um 0,1 mm verschiebt), Dicke aufmass, nur wo das volle Profil Material hat
    schichten = []
    for f, v, st in treffer:
        pl = _ebene(f)
        bb = Bnd_Box()
        BRepBndLib.Add_s(st, bb)
        mn, mx = bb.CornerMin(), bb.CornerMax()
        uv = [ElSLib.Parameters_s(pl, gp_Pnt(x, y, z)) for x in (mn.X(), mx.X()) for y in (mn.Y(), mx.Y())
              for z in (mn.Z(), mx.Z())]
        rand = NULL_RAND
        mf = BRepBuilderAPI_MakeFace(pl, min(p[0] for p in uv) - rand, max(p[0] for p in uv) + rand,
                                     min(p[1] for p in uv) - rand, max(p[1] for p in uv) + rand)
        if not mf.IsDone():
            return lok, 0
        sch = _boolesch("common", BRepPrimAPI_MakePrism(mf.Face(), gp_Vec(*(x * aufmass for x in v))).Shape(), profil)
        if sch is None:
            return lok, 0
        schichten.append(sch)
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    neu = lok
    for st in schichten:
        op = boolesch("plus", neu, st)
        if not op.IsDone():
            return lok, 0
        neu = op.Shape()
    u = ShapeUpgrade_UnifySameDomain(neu, True, True, False)
    u.Build()
    neu = u.Shape()
    v0 = _volumen(lok)
    if len(_liste(neu, TopAbs_SOLID)) != 1 or not v0 < _volumen(neu) <= v0 + sum(_volumen(st) for st in schichten) + 1e-6:
        return lok, 0
    return TopoDS.Solid(_liste(neu, TopAbs_SOLID)[0]), len(treffer)


FASE_EBEN = 0.1        # mm: so eben muss die Außenkante einer Fase sein, damit ihre Maße gelten (Kegel um das Ende)


def _fase_mass(lagen, ende, zmin, zmax, wand, s_aussen=None):
    """Maße einer Fase am Ende (Patrick 25.11.2026, im Editor wie in der STEP; als 3D-Schnitt nur durch die ganze Wand
    und mit 3D-Bearbeitung): fase_tiefe = Abstand der Außenkante vom Ende längs der Achse [mm], fase_winkel = Neigung
    der Fasenfläche gegen die Senkrechte zur Oberfläche [°], fase_ganze_wand = keine ebene Stirnfläche bleibt stehen
    (die Fase geht durch die ganze Wand), fase_hoehe = wie tief die Fase am Ende in die Wand reicht (von außen, [mm];
    ganze Wand = Wandstärke). Nur für eine einzige, ebene Außenkante um das Ende (sonst leer)."""
    if len(lagen) != 1 or wand <= 0:
        return {}
    z, spanne, flaechen = lagen[0]
    if spanne > FASE_EBEN:
        return {}
    tiefe = z - zmin if ende == "A" else zmax - z
    if tiefe <= 0:
        return {}
    stirn = 0.0             # ebene Stirnfläche senkrecht zur Achse am Ende (Rest der Wand neben der Fase)
    for f in flaechen:
        pl = _ebene(f)
        if pl is not None and abs(abs(pl.Axis().Direction().Z()) - 1) < TOL_PARALLEL:
            stirn += _flaeche(f)
    ganz = stirn < 1.0
    hoehe = wand
    if not ganz and s_aussen:
        z_ende = zmin if ende == "A" else zmax
        am_ende = [BRep_Tool.Pnt_s(TopoDS.Vertex(v)) for f in flaechen if _ebene(f) is None or
                   abs(_ebene(f).Axis().Direction().Z()) < 1 - TOL_PARALLEL for v in _liste(f, TopAbs_VERTEX)]
        am_ende = [p for p in am_ende if abs(p.Z() - z_ende) < 0.05]
        if am_ende:
            hoehe = min(wand, max(_abstand_zug(p.X(), p.Y(), s_aussen) for p in am_ende))
    return dict(fase_tiefe=round(tiefe, 3), fase_winkel=round(math.degrees(math.atan2(tiefe, hoehe)), 2),
                fase_ganze_wand=ganz, fase_hoehe=round(hoehe, 3))


def _fase_ende(flaechen, zmin, zmax, gz0, gz1, tol=0.01):
    """'A' bzw. 'B', wenn ein Merkmal eine Fase am Ende ist: seine Flächen reichen bis an das Ende (z min bzw. max),
    die Außenkanten (gz0..gz1) liegen aber davor, höchstens FASE_TIEFE entfernt (Schlitze und Ausklinkungen
    reichen mit ihren Außenkanten bis ans Ende). Sonst None."""
    bb = Bnd_Box()
    for f in flaechen:
        BRepBndLib.AddOptimal_s(f, bb, False, False)
    if bb.IsVoid():
        return None
    fz0, fz1 = bb.CornerMin().Z(), bb.CornerMax().Z()
    if zmax - fz1 < tol and zmax - gz1 > tol and zmax - gz0 <= FASE_TIEFE:
        return "B"
    if fz0 - zmin < tol and gz0 - zmin > tol and gz1 - zmin <= FASE_TIEFE:
        return "A"
    return None


SCHWENK_3D = 0.5    # Grad: ab dieser Abweichung von 90° zur Rohroberfläche ist ein Schnitt eine 3D-Bearbeitung


def schwenk(flaechen, kanten, abw, schritt=2.0):
    """Größter Winkel [Grad] zwischen Schnittfläche und Senkrechter zur Rohroberfläche entlang der Schnittkanten
    (Kanten zur Außenwand), STEP-JSON 1.10. 0 = Strahl senkrecht zur Oberfläche (2D, auch bei einer Gehrung), sonst
    3D (Patrick 23.10.2026: nur 3D, wenn die Geometrie nicht 90° zur Oberfläche steht). None, wenn nichts messbar."""
    from OCP.GeomAPI import GeomAPI_ProjectPointOnSurf
    from OCP.GeomLProp import GeomLProp_SLProps
    flaechen = [BRep_Tool.Surface_s(TopoDS.Face(f)) for f in flaechen]
    projektion = []         # je Fläche einmal einrichten, je Punkt nur Perform (gleiches Ergebnis, Performance 21.11.)
    for sf in flaechen:
        pr = GeomAPI_ProjectPointOnSurf()
        pr.Init(sf, *sf.Bounds())
        projektion.append((sf, pr))
    groesster = None
    for p in _punkte_kanten(kanten, schritt):
        beste = None
        for sf, pr in projektion:
            pr.Perform(p)
            if pr.NbPoints() and (beste is None or pr.LowerDistance() < beste[0]):
                beste = (pr.LowerDistance(), sf, pr.LowerDistanceParameters())
        if beste is None or beste[0] > 0.05:
            continue
        lp = GeomLProp_SLProps(beste[1], beste[2][0], beste[2][1], 1, 1e-6)
        if not lp.IsNormalDefined():
            continue
        n = lp.Normal()
        uc = abw.u(p.X(), p.Y())
        (_, ax_, ay_), (_, bx_, by_) = abw.punkt(uc - 0.5), abw.punkt(uc + 0.5)
        tl = math.hypot(bx_ - ax_, by_ - ay_)
        if tl < 1e-9:
            continue
        c = abs(n.X() * (by_ - ay_) / tl - n.Y() * (bx_ - ax_) / tl)      # Flächennormale · Wandnormale
        w = math.degrees(math.asin(min(1.0, c)))
        groesster = w if groesster is None else max(groesster, w)
    return None if groesster is None else round(groesster, 2)


def _ende_flaechen(flaechen, kanten, cx, cy, ref, z_ref, tol=0.1):
    """3D-Ende (komplex: mehrere Ebenen, Zylinder quer zur Rohrachse) als Flächen für den Schneidweg-Rechner (STEP-JSON
    1.9): Querschnitt um (cx, cy), gedreht wie _endform (Y = 0°-Richtung), z ab z_ref. Ebene ['E', gx, gy, c] mit
    z = c + gx·x + gy·y, Zylinder ['Z', ux, uy, ax, ay, az, r, vz] (Achse quer zum Rohr in Richtung (ux, uy) durch
    (ax, ay, az), vz = +1 obere bzw. −1 untere Hälfte). Die Schnittfläche über einem Punkt ist das Minimum bzw. Maximum
    der Flächen ('huelle'); gewählt wird, was die gemessene Schnittkontur (Kanten zur Außenwand) innerhalb tol trifft.
    Ergebnis dict(flaechen, huelle) oder None (andere Flächen, längs liegende Ebenen, keine Hülle passt)."""
    r = math.radians(ref)
    cr, sr = math.cos(r), math.sin(r)

    def dreh(x, y):
        return x * cr + y * sr, -x * sr + y * cr
    out = []
    for f in flaechen:
        sf = BRepAdaptor_Surface(TopoDS.Face(f))
        pl = _ebene(f)
        if pl is not None:
            d, p0 = pl.Axis().Direction(), pl.Location()
            n = (d.X(), d.Y(), d.Z()) if d.Z() >= 0 else (-d.X(), -d.Y(), -d.Z())
            if n[2] < 0.1:          # Ebene längs zum Rohr: keine Höhe über dem Querschnitt
                return None
            nx, ny = dreh(n[0], n[1])
            px, py = dreh(p0.X() - cx, p0.Y() - cy)
            gx, gy = -nx / n[2], -ny / n[2]
            e = ["E", round(gx, 6), round(gy, 6), round(p0.Z() - z_ref - gx * px - gy * py, 4)]
            if not any(all(abs(a - b) < 1e-4 for a, b in zip(e[1:], x[1:])) for x in out if x[0] == "E"):
                out.append(e)
        elif sf.GetType() == GeomAbs_Cylinder:
            zyl = sf.Cylinder()
            ax = zyl.Axis()
            d, l0 = ax.Direction(), ax.Location()
            if abs(d.Z()) > 1e-3:   # Achse nicht quer zum Rohr
                return None
            ux, uy = dreh(d.X(), d.Y())
            lg = math.hypot(ux, uy)
            ux, uy = ux / lg, uy / lg
            axx, ayy = dreh(l0.X() - cx, l0.Y() - cy)
            az = l0.Z() - z_ref
            u0, u1, v0, v1 = sf.FirstUParameter(), sf.LastUParameter(), sf.FirstVParameter(), sf.LastVParameter()
            pm = sf.Value((u0 + u1) / 2, (v0 + v1) / 2)
            vz = 1 if pm.Z() - z_ref >= az else -1
            e = ["Z", round(ux, 6), round(uy, 6), round(axx, 4), round(ayy, 4), round(az, 4), round(zyl.Radius(), 4),
                 vz]
            if e not in out:
                out.append(e)
        else:
            return None
    if not out:
        return None

    def hoehe(f, x, y):
        if f[0] == "E":
            return f[3] + f[1] * x + f[2] * y
        _, ux, uy, ax_, ay_, az_, rr, vz_ = f
        q = -(x - ax_) * uy + (y - ay_) * ux
        return None if abs(q) > rr + 1e-6 else az_ + vz_ * math.sqrt(max(rr * rr - q * q, 0.0))
    pts = []
    for p in _punkte_kanten(kanten, 1.0):
        x, y = dreh(p.X() - cx, p.Y() - cy)
        pts.append((x, y, p.Z() - z_ref))
    beste = None
    for huelle, wahl in (("min", min), ("max", max)):
        fehler = 0.0
        for x, y, z in pts:
            h = [v for v in (hoehe(f, x, y) for f in out) if v is not None]
            fehler = max(fehler, abs(wahl(h) - z) if h else math.inf)
        if fehler <= tol and (beste is None or fehler < beste[0]):
            beste = (fehler, huelle)
    return dict(flaechen=out, huelle=beste[1]) if beste else None


def _gegenrohre(flaechen, cx, cy, ref, ende, r_rohr, tol=0.05):
    """Ende an zwei runden Gegenrohren (Y- oder K-Knoten, Geometrie-Katalog B07): alle Schnittflächen liegen auf
    genau zwei Zylindern, deren Achsen das Rohr kreuzen. Ergebnis [dict wie _gegenrohr, je Gegenrohr] (größerer
    Durchmesser zuerst) oder None. Jedes Gegenrohr trägt nur einen Teil des Umfangs, daher ohne die Prüfung, dass es
    das Rohr ganz umfasst."""
    gruppen = []
    for f in flaechen:
        sf = BRepAdaptor_Surface(TopoDS.Face(f))
        if sf.GetType() != GeomAbs_Cylinder:
            return None
        z = sf.Cylinder()
        d, p = z.Axis().Direction(), z.Axis().Location()
        dv = gp_Vec(d.X(), d.Y(), d.Z())
        for g in gruppen:
            r0, d0, p0, fl = g
            if abs(z.Radius() - r0) <= tol and abs(abs(d0.Dot(dv)) - 1) <= 1e-6 and \
                    gp_Vec(p0, p).Crossed(d0).Magnitude() <= tol:
                fl.append(f)
                break
        else:
            gruppen.append((z.Radius(), dv, p, [f]))
    if len(gruppen) != 2:
        return None
    erg = [_gegenrohr(g[3], cx, cy, ref, ende, r_rohr, tol, voll=False) for g in gruppen]
    if any(e is None for e in erg):
        return None
    for e in erg:
        e["winkel"] += 0.0                      # −0,0 → 0,0
    return sorted(erg, key=lambda e: -e["d"])


def _gegenrohr(flaechen, cx, cy, ref, ende, r_rohr, tol=0.05, voll=True):
    """Rohranschluss (Sattel-/Fischmaulschnitt, Patrick 30.10.2026, STEP-JSON 1.24): alle Schnittflächen des Endes
    liegen auf einem Zylinder, dessen Achse das Rohr kreuzt (rechtwinklig oder schräg, auch mit Versatz) und der das
    Rohr quer ganz umfasst = das Ende sitzt auf einem runden Gegenrohr. Ergebnis dict(d = Ø des Gegenrohrs,
    richtung = Umfangswinkel (Zählung wie _Abwicklung.theta) der Gegenrohrachse quer gesehen, zu dem hin das Teil
    länger ist, winkel = Neigung der Achsen gegen rechtwinklig [≥ 0°], versatz = Abstand der Gegenrohrachse von der
    Rohrachse in Richtung richtung + 90°) oder None (andere Flächen, mehrere Zylinder, Achse längs, zu klein).
    voll=False (Teil eines Knotens, _gegenrohre): ohne Prüfung, dass das Gegenrohr das Rohr quer ganz umfasst."""
    zyl = None
    for f in flaechen:
        sf = BRepAdaptor_Surface(TopoDS.Face(f))
        if sf.GetType() != GeomAbs_Cylinder:
            return None
        z = sf.Cylinder()
        d, p = z.Axis().Direction(), z.Axis().Location()
        if zyl is None:
            zyl = (z.Radius(), gp_Vec(d.X(), d.Y(), d.Z()), p)
            continue
        r0, d0, p0 = zyl
        if abs(z.Radius() - r0) > tol or abs(abs(d0.Dot(gp_Vec(d.X(), d.Y(), d.Z()))) - 1) > 1e-6 or \
                gp_Vec(p0, p).Crossed(d0).Magnitude() > tol:
            return None
    if zyl is None:
        return None
    r, ax, p = zyl
    hx, hy, az = ax.X(), ax.Y(), ax.Z() * (1 if ende == "B" else -1)    # az: Achse zum Teilende hin
    h = math.hypot(hx, hy)
    if h < math.sin(math.radians(10)):          # Achse fast längs zum Rohr: kein Anschluss
        return None
    if az < -1e-9 or abs(az) <= 1e-9 and (math.degrees(math.atan2(-hx, hy)) - ref) % 360 >= 180:
        hx, hy, az = -hx, -hy, -az
    richtung = (math.degrees(math.atan2(-hx, hy)) - ref) % 360
    # Versatz: Lage der Achse quer, in Richtung (richtung + 90°) = (−cos, −sin) im Messsystem gedreht um ref
    nx, ny = -hy / h, hx / h                    # quer zur Achse in der Querschnittsebene
    th_n = (math.degrees(math.atan2(-nx, ny)) - ref) % 360
    versatz = (p.X() - cx) * nx + (p.Y() - cy) * ny
    if abs((th_n - richtung) % 360 - 90) > 1:   # nx, ny zeigt auf richtung − 90°: umdrehen
        versatz = -versatz
    if voll and abs(versatz) + r_rohr > r + tol:   # Rohr ragt seitlich über das Gegenrohr: kein voller Anschluss
        return None
    return dict(d=round(2 * r, 3), richtung=round(richtung, 3) % 360,
                winkel=round(math.degrees(math.atan2(az, h)), 3), versatz=round(versatz, 3))


def _stutzen(ax, d, abw, ref, zmin):
    """Achse einer Rundbohrung als Gegenrohr (Durchbruch für einen Stutzen, Patrick 31.10.2026, STEP-JSON 1.25):
    dict(d, richtung = Umfangswinkel (wie _Abwicklung.theta) der Achse quer gesehen, nach außen, winkel = Neigung
    gegen die Senkrechte zur Rohrachse [°, + = außen zu Ende B], versatz = Abstand der Achse von der Rohrachse in
    Richtung richtung + 90° [mm], x = Kreuzungsstelle der Achsen längs ab Ende A [mm]) oder None (Achse fast längs)."""
    da, pa = ax.Direction(), ax.Location()
    hx, hy, hz = da.X(), da.Y(), da.Z()
    h = math.hypot(hx, hy)
    if h < math.sin(math.radians(10)):
        return None
    w = math.radians((d.get("winkel") or 0.0) + ref)
    if hx * -math.sin(w) + hy * math.cos(w) < 0:      # Achse nach außen, zur Bohrung hin
        hx, hy, hz = -hx, -hy, -hz
    richtung = (math.degrees(math.atan2(-hx, hy)) - ref) % 360
    nx, ny = -hy / h, hx / h                        # quer zur Achse in der Querschnittsebene
    th_n = (math.degrees(math.atan2(-nx, ny)) - ref) % 360
    if abs((th_n - richtung) % 360 - 90) > 1:
        nx, ny = -nx, -ny
    px, py = pa.X() - abw.cx, pa.Y() - abw.cy
    versatz = px * nx + py * ny
    # Kreuzungsstelle: Punkt der Gegenrohrachse über der Rohrachse (Abstand quer = versatz), dort z
    s = -(px * hx + py * hy) / (h * h)
    x = pa.Z() + s * hz - zmin
    return dict(d=d.get("durchmesser"), richtung=round(richtung, 3) % 360, winkel=round(math.degrees(math.atan2(hz, h)), 3) + 0.0,
                versatz=round(versatz, 3) + 0.0, x=round(x, 3))


def _zylinder_innen(f, z):
    """True, wenn die Zylinderfläche eine Bohrungswand ist: ihre Normale (aus dem Material heraus, Orientierung der
    Fläche beachtet) zeigt zur Zylinderachse hin. Ein abgedrehter Absatz außen zeigt von der Achse weg."""
    from OCP.BRepGProp import BRepGProp_Face
    sf = BRepAdaptor_Surface(TopoDS.Face(f))
    u = (sf.FirstUParameter() + sf.LastUParameter()) / 2
    v = (sf.FirstVParameter() + sf.LastVParameter()) / 2
    p, n = gp_Pnt(), gp_Vec()
    BRepGProp_Face(TopoDS.Face(f)).Normal(u, v, p, n)
    a, q = z.Axis().Direction(), z.Axis().Location()
    w = gp_Vec(q, p)
    radial = w - gp_Vec(a) * w.Dot(gp_Vec(a))      # vom Achspunkt zur Fläche, quer zur Achse
    return radial.Magnitude() > 1e-9 and n.Dot(radial) < 0


def _laengs_zylinder(f, r_aussen):
    """Kurze Zylinderfläche INNEN mit Achse längs der Rohrachse (z im lokalen System): eine Aufbohrung am Ende,
    höchstens AUFBOHRUNG_TIEFE × Ø tief (wie step_drehfraes._rohr_enden_aufgebohrt). Radien, die längs durchlaufen
    (z. B. innen im U-Profil), zählen nicht; ein Absatz außen (abgedrehtes Ende, Normale von der Achse weg) auch nicht,
    den kann der Laser nicht machen (Codex-Befund)."""
    z = _zylinder(f)
    if z is None or abs(z.Axis().Direction().Z()) <= 1 - 1e-6:
        return False
    if not r_aussen or z.Radius() >= r_aussen - 0.01 or not _zylinder_innen(f, z):
        return False
    b = Bnd_Box()
    BRepBndLib.Add_s(f, b, False)
    return not b.IsVoid() and b.CornerMax().Z() - b.CornerMin().Z() <= AUFBOHRUNG_TIEFE * 2 * z.Radius()


def _endform(flaechen, laenge, ref=0.0, ende="B", rund=False, r_aussen=None):
    """Form eines Endes aus seinen Schnittflächen: gerade, Gehrung (Neigung um eine Querachse), Schrägschnitt zwei-
    achsig oder komplex (mehrere Ebenen, gekrümmt: Ausklinkung, Sattel …). Winkel in Grad gegen den geraden Schnitt:
    gehrung = Gesamtneigung, um_x = Neigung zur 0°-Richtung hin (Drehung um die Querachse 270°–90°), um_y = Neigung
    zur 270°-Richtung hin (Drehung um die Querachse 0°–180°). ref: Bezugsrichtung 0° (siehe _bezug).
    richtung (nur ebene schräge Enden): Umfangswinkel (Zählung wie _Abwicklung.theta: von Ende A gesehen 0° oben,
    90° rechts), in dem das Teil an diesem Ende am längsten ist; ende = 'A' oder 'B'. r_aussen: Außenradius des
    Rundrohrs (Aufbohrung innen erkennen)."""
    normalen = []
    if rund and any(_ebene(f) is not None for f in flaechen):
        # aufgebohrtes Rundrohr-Ende (G2, Katalog B09): die Bohrungswand innen läuft längs der Rohrachse und wird
        # nicht gelasert; sie bestimmt die Form des Schnitts nicht (vorher „komplex“ statt gerade). Nur Rundrohr:
        # bei Profilen mit Eckradien liegen kurze Radiusstücke am Ende, die keine Bohrung sind (U-Profil P01).
        ohne = [f for f in flaechen if not _laengs_zylinder(f, r_aussen)]
        aufgebohrt, flaechen = len(ohne) < len(flaechen), ohne
    else:
        aufgebohrt = False
    for f in flaechen:
        pl = _ebene(f)
        if pl is None:
            return dict(form="komplex", gehrung=None, um_x=None, um_y=None, richtung=None,
                        schnittlaenge=round(laenge, 2))
        d = pl.Axis().Direction()
        n = (d.X(), d.Y(), d.Z()) if d.Z() >= 0 else (-d.X(), -d.Y(), -d.Z())
        if not any(sum(a * b for a, b in zip(n, m)) > 1 - 1e-6 for m in normalen):
            normalen.append(n)
    if len(normalen) != 1:
        return dict(form="komplex", gehrung=None, um_x=None, um_y=None, richtung=None,
                    schnittlaenge=round(laenge, 2))
    nx0, ny0, nz = normalen[0]
    r = math.radians(ref)      # Querachsen so drehen, dass Y in die 0°-Richtung zeigt
    nx, ny = nx0 * math.cos(r) + ny0 * math.sin(r), -nx0 * math.sin(r) + ny0 * math.cos(r)
    ges = math.degrees(math.acos(min(1.0, nz)))
    um_x, um_y = math.degrees(math.atan2(abs(ny), nz)), math.degrees(math.atan2(abs(nx), nz))
    form = "gerade" if ges < 0.05 else "Gehrung" if min(um_x, um_y) < 0.05 else "Schrägschnitt zweiachsig"
    if rund and ENDE_A != "datei" and form == "Schrägschnitt zweiachsig":
        # Rundrohr: die Zerlegung in um_x/um_y hängt nur von der Bezugsrichtung ab; eben schräg = Gehrung mit Richtung
        form, um_x, um_y = "Gehrung", 0.0, ges
    # Ebene z = c − (nx·x + ny·y) / nz: Ende B ist in Richtung −(nx, ny) am längsten, Ende A in Richtung +(nx, ny)
    richtung = None
    if form != "gerade":
        dx, dy = (-nx0, -ny0) if ende == "B" else (nx0, ny0)
        richtung = round((math.degrees(math.atan2(-dx, dy)) - ref) % 360, 1) % 360
    e = dict(form=form, gehrung=round(ges, 2), um_x=round(um_x, 2), um_y=round(um_y, 2), richtung=richtung,
             schnittlaenge=round(laenge, 2))
    if aufgebohrt:
        e["aufgebohrt"] = True
    return e


def _offen_auswerten(t, lok, aussen, passend, x0, y0, x1, y1, zmin, netz):
    """Profil mit einer Kontur im Querschnitt (U, C, L, Flach-, Vierkant-, Rundstahl): Form, Maße, Wandstärken.
    Konturen werden bei diesen Profilen noch nicht ausgewertet (sie werden auch noch nicht kalkuliert)."""
    messungen = []
    for z, wsz in passend:
        messungen += _wand_messungen(wsz, False, z - zmin)
    werte = sorted(m[3] for m in messungen)
    wand = werte[len(werte) // 2] if werte else 0.0
    seiten = {}
    for m in messungen:
        seiten.setdefault(m[4][0], []).append(m[3])
    je_seite = {k: sorted(v)[len(v) // 2] for k, v in seiten.items()}
    erg = _offenes_profil(aussen, t.flaeche, x0, y0, x1, y1, je_seite)
    if erg is None:
        t.profilform, t.abm_a, t.abm_b = "offenes Sonderprofil", max(x1 - x0, y1 - y0), min(x1 - x0, y1 - y0)
        t.hinweise.append("Offenes Profil nicht erkannt, Fläche manuell prüfen")
        t.sicherheit["profil"] = "unsicher"
    else:
        t.profilform, t.abm_a, t.abm_b, bemerkung = erg[:4]
        zusatz = erg[4] if len(erg) > 4 else {}
        t.sicherheit["profil"] = "unsicher" if bemerkung.startswith(LAENGSFASEN_TEXT) else "sicher"
        if bemerkung:
            t.hinweise.append(bemerkung)
        if zusatz:
            t.stegdicke, t.flanschdicke = zusatz["stegdicke"], zusatz["flanschdicke"]
            t.symmetrisch, t.radius = zusatz["symmetrisch"], zusatz["radius"]
    if t.profilform in ("Flachstahl", "Vierkantstahl", "Rundstahl"):
        t.wandstaerke = 0.0          # Vollprofil: keine Wand
        t.sicherheit["wandstaerke"] = "sicher"
    elif werte:
        t.wand_messungen = messungen
        if max(werte) - min(werte) <= TOL_WAND_GLEICH:
            t.wandstaerke = wand
            t.sicherheit["wandstaerke"] = "sicher" if len(werte) >= 4 else "wahrscheinlich"
        elif all(max(v) - min(v) <= TOL_WAND_GLEICH for v in seiten.values()):
            t.wandstaerke = min(je_seite.values())    # z. B. Steg und Flansch verschieden dick
            t.sicherheit["wandstaerke"] = "wahrscheinlich"
            t.hinweise.append("Wandstärken verschieden: " + ", ".join(
                f"{'senkrecht' if k == 'x' else 'waagerecht'} {v:.2f} mm" for k, v in sorted(je_seite.items())))
        else:
            t.wandstaerke = min(werte)
            t.sicherheit["wandstaerke"] = "unsicher"
            t.hinweise.append(f"Wandstärke nicht einheitlich: {min(werte):.2f} bis {max(werte):.2f} mm")
    if t.profilform in TRAEGER:
        # Steg und Flansch sind bei Trägern verschieden dick: Wandstärke = Stegdicke, Flanschdicke eigenes Feld
        t.hinweise = [h for h in t.hinweise if not h.startswith("Wandstärke")]
        t.wandstaerke = t.stegdicke
        t.sicherheit["wandstaerke"] = "sicher"
    if t.profilform in ("U-Profil", "L-Profil", "C-Profil") + TRAEGER:   # C: Kantprofile (Patrick 03.11.2026)
        tf = t.flanschdicke or t.wandstaerke
        if t.profilform == "U-Profil" and len(je_seite) == 2:      # Steg dünner als die Flansche (UPN)
            tf = max(je_seite.values())
        t.normprofil = normprofile.zuordnen(t.profilform, t.abm_a, t.abm_b, t.wandstaerke, tf, t.flaeche) or ""
        if t.normprofil and t.profilform == "U-Profil":
            t.stegdicke, t.flanschdicke = t.wandstaerke, tf
            t.hinweise = [h for h in t.hinweise if not h.startswith("Wandstärken verschieden")]
            t.sicherheit["wandstaerke"] = "sicher"
    if t.profilform == "C-Profil" and not t.normprofil:
        _halfenschiene(t, werte)
    if t.profilform in OFFEN_KALKULIERT:
        return _offen_konturen(t, lok, aussen, zmin, netz)
    t.sicherheit["konturen"] = "nicht ausgewertet"
    t.hinweise.append(f"{t.profilform}: wird noch nicht kalkuliert, Konturen nicht ausgewertet")
    if netz:
        faces = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(lok, TopAbs_FACE, faces)
        t.netz = dreiecksnetz(lok, faces, {i: "A" for i in range(1, faces.Extent() + 1)}, [], zmin,
                              max(t.abm_a, t.abm_b))
    return t


# Offene Profile, die das Programm kalkuliert (Patrick 20.10.2026: Plan Frage 2 b). Vierkant- und Rundstahl
# (Vollmaterial) und nicht erkannte offene Profile bleiben nur gemeldet.
OFFEN_KALKULIERT = ("U-Profil", "C-Profil", "L-Profil", "Flachstahl", "I-/H-Träger", "T-Profil")
TRAEGER = ("I-/H-Träger", "T-Profil")      # seit 20.10.2026 erkannt und kalkuliert (Frage 2 a)


def _normale(face, p):
    """Nach außen zeigende Flächennormale (x, y, z) im Punkt p (auf der Fläche) oder None."""
    from OCP.ShapeAnalysis import ShapeAnalysis_Surface
    from OCP.BRepGProp import BRepGProp_Face
    f = TopoDS.Face(face)
    uv = ShapeAnalysis_Surface(BRep_Tool.Surface_s(f)).ValueOfUV(p, 1e-3)
    q, v = gp_Pnt(), gp_Vec()
    BRepGProp_Face(f).Normal(uv.X(), uv.Y(), q, v)
    m = v.Magnitude()
    return (v.X() / m, v.Y() / m, v.Z() / m) if m > 1e-12 else None


def _zuege_xyz(kanten, cx, cy, zmin, tol=0.02):
    """Kanten einer Kontur als geordnete Züge [[x, y, z], …] (x, y um die Mitte cx, cy des Querschnitts, z ab Ende A),
    ausgedünnt (Douglas-Peucker räumlich, Abweichung höchstens tol) und auf 0,01 mm gerundet; [] wenn sich nichts
    ordnen lässt. Offene Profile (STEP-JSON 1.21): daraus legt das Programm den echten Umriss auf die Flächen der
    Skizze (wie "umriss" bei Hohlprofilen)."""
    seq = TopTools_HSequenceOfShape()
    for e in kanten:
        seq.Append(e)
    try:
        wires = ShapeAnalysis_FreeBounds.ConnectEdgesToWires_s(seq, 1e-3, False)
        draehte = [TopoDS.Wire(wires.Value(i)) for i in range(1, wires.Length() + 1)]
    except Exception:  # Umriss ist nur Zusatz
        return []

    def dp(a):
        if len(a) < 3:
            return a
        p0, p1 = a[0], a[-1]
        v = [p1[i] - p0[i] for i in range(3)]
        lg = math.sqrt(sum(x * x for x in v))

        def abst(q):
            w = [q[i] - p0[i] for i in range(3)]
            if lg < 1e-9:
                return math.sqrt(sum(x * x for x in w))
            c = [w[1] * v[2] - w[2] * v[1], w[2] * v[0] - w[0] * v[2], w[0] * v[1] - w[1] * v[0]]
            return math.sqrt(sum(x * x for x in c)) / lg
        ab = [abst(q) for q in a[1:-1]]
        i = max(range(len(ab)), key=ab.__getitem__)
        if ab[i] <= tol:
            return [a[0], a[-1]]
        return dp(a[:i + 2])[:-1] + dp(a[i + 1:])
    out = []
    for w in draehte:
        pk = [(q.X() - cx, q.Y() - cy, q.Z() - zmin) for q in _draht_punkte(w, 0.25)]
        if len(pk) < 3:
            continue
        j = max(range(len(pk)), key=lambda i: math.dist(pk[i], pk[0]))
        pk = dp(pk[:j + 1])[:-1] + dp(pk[j:] + [pk[0]])[:-1]
        out.append([[round(x, 2), round(y, 2), round(z, 2)] for x, y, z in pk])
    return out


def bb_ausdehnung(kanten):
    """Größte Ausdehnung der Kanten (x, y, z) in mm."""
    bb = Bnd_Box()
    for e in kanten:
        BRepBndLib.AddOptimal_s(e, bb, False, False)
    mn, mx = bb.CornerMin(), bb.CornerMax()
    return mx.X() - mn.X(), mx.Y() - mn.Y(), mx.Z() - mn.Z()


def _offen_konturen(t, lok, aussen, zmin, netz):
    """Schnitte an offenen Profilen (U, C, L, Flachstahl). Profil und Wand liegen auf einer einzigen Kontur; eine
    Fläche, die nicht auf ihr liegt, gehört zu einem Merkmal (Ende, Bohrung, Ausschnitt). Ein Merkmal geht durch,
    wenn es Wandflächen beider Seiten der Wand berührt (Normalen entgegengesetzt), sonst ist es eine Gravur oder
    Sackbohrung. Der Laser schneidet von einer Seite: Schnittlänge = halbe Länge der Kanten zur Wand (oben und
    unten je einmal), Einstiche = halbe Anzahl Konturzüge (aufgerundet). Lage: z ab Ende A und "querlage" = Mitte
    (x, y) im Querschnitt um die Mitte des Hüllrechtecks; dazu steht bei Ende A der Umriss ("querschnitt"). Die
    Fläche (Steg, Flansch, Schenkel) bestimmt das Programm daraus (rohrlaser.step.offen_lage)."""
    zmax = zmin + t.laenge
    s_aussen = _strecken(aussen)
    # Lage im Querschnitt (für die Fläche im Programm): Mitte des Hüllrechtecks, Umriss als Punkte darum
    qx = [v for st in s_aussen for v in (st[0], st[2])]
    qy = [v for st in s_aussen for v in (st[1], st[3])]
    qcx, qcy = (max(qx) + min(qx)) / 2, (max(qy) + min(qy)) / 2
    schritt_q = max(1, len(s_aussen) // 160)
    querschnitt = [[round(st[0] - qcx, 2), round(st[1] - qcy, 2)] for st in s_aussen[::schritt_q]]

    def quer_lage(bb):
        mn, mx = bb.CornerMin(), bb.CornerMax()
        return dict(x=round((mn.X() + mx.X()) / 2 - qcx, 2), y=round((mn.Y() + mx.Y()) / 2 - qcy, 2))
    faces = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(lok, TopAbs_FACE, faces)

    def punkte(face):
        pts = [BRep_Tool.Pnt_s(TopoDS.Vertex(v)) for v in _liste(face, TopAbs_VERTEX)]
        for e in _liste(face, TopAbs_EDGE):
            c = BRepAdaptor_Curve(TopoDS.Edge(e))
            for u in (0.25, 0.5, 0.75):
                pts.append(c.Value(c.FirstParameter() + u * (c.LastParameter() - c.FirstParameter())))
        return pts

    art, fl_art = {}, {"A": 0.0, "S": 0.0}
    for i in range(1, faces.Extent() + 1):
        f = faces.FindKey(i)
        # Wandflächen liegen auf der Kontur und laufen längs; eine Stirnfläche hat ihren Rand auch auf der Kontur
        pl = _ebene(f)
        laengs = pl is None or abs(pl.Axis().Direction().Z()) < 1e-3
        # Zylinder quer zur Profilachse ist nie Wand, auch wenn sein Rand ganz auf der Kontur liegt (Supportpaket
        # 03.12.2026: Ausschnitt Ø24 in den Lippen der Halfenschiene, oben Außenseite, unten Lippe, seitlich Schlitz)
        zy = _zylinder(f) if pl is None else None
        if zy is not None and abs(zy.Axis().Direction().Z()) < 0.99:
            laengs = False
        art[i] = "A" if laengs and all(_nah_zug(p.X(), p.Y(), s_aussen, TOL_WAND) for p in punkte(f)) else "S"
        fl_art[art[i]] += _flaeche(f)
    if fl_art["S"] > fl_art["A"]:
        t.hinweise.append("Erkennung unsicher: Schnittflächen größer als die Profilflächen, Konturen nicht "
                          "ausgewertet. Teil bitte prüfen.")
        t.sicherheit["konturen"] = "unsicher"
        return t
    kf = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(lok, TopAbs_EDGE, TopAbs_FACE, kf)
    vmap = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(lok, TopAbs_VERTEX, vmap)
    eltern = {}

    def finde(x):
        while eltern.setdefault(x, x) != x:
            eltern[x] = eltern[eltern[x]]
            x = eltern[x]
        return x
    kanten_info = []
    for i in range(1, kf.Extent() + 1):
        fi = {faces.FindIndex(f) for f in kf.FindFromIndex(i)}
        kanten_info.append((kf.FindKey(i), fi))
        sf = [f for f in fi if art[f] == "S"]
        for f in sf[1:]:
            eltern[finde(f)] = finde(sf[0])
    merkmale = {}
    for f, a_ in art.items():
        if a_ == "S":
            merkmale.setdefault(finde(f), dict(faces=[], kanten=[], normalen=[]))["faces"].append(f)
    for e, fi in kanten_info:
        s_f = [f for f in fi if art[f] == "S"]
        a_f = [f for f in fi if art[f] == "A"]
        if s_f and a_f:
            m = merkmale[finde(s_f[0])]
            m["kanten"].append(e)
            c = BRepAdaptor_Curve(TopoDS.Edge(e))
            n = _normale(faces.FindKey(a_f[0]), c.Value((c.FirstParameter() + c.LastParameter()) / 2))
            if n:
                m["normalen"].append(n)

    def zuege(kanten):
        ve = {}

        def fv(x):
            while ve.setdefault(x, x) != x:
                ve[x] = ve[ve[x]]
                x = ve[x]
            return x
        for e in kanten:
            vs = [vmap.FindIndex(v) for v in _liste(e, TopAbs_VERTEX)]
            for v in vs:
                ve[fv(v)] = fv(vs[0])
        out = {}
        for e in kanten:
            out.setdefault(fv(vmap.FindIndex(_liste(e, TopAbs_VERTEX)[0])), []).append(e)
        return list(out.values())

    TOL_Z = 0.01
    enden = {"EA": [[], 0.0, []], "EB": [[], 0.0, []]}     # Flächen, Schnittlänge, Kanten je Ende
    liste, bohrungen = _KonturListe(), {}
    for m in merkmale.values():
        kanten = m["kanten"]
        liste.aktuell = kanten
        if not kanten:
            continue
        laenge = sum(_kantenlaenge(e) for e in kanten)
        zg = zuege(kanten)
        nm = m["normalen"]
        durch = any(sum(p * q for p, q in zip(a_, b_)) < -0.5 for i, a_ in enumerate(nm) for b_ in nm[i + 1:])
        bb = Bnd_Box()
        for e in kanten:
            BRepBndLib.AddOptimal_s(e, bb, False, False)
        gz0, gz1 = bb.CornerMin().Z(), bb.CornerMax().Z()
        # Rundbohrung: nur Zylinderflächen gleichen Radius quer zur Achse (Sackbohrung: dazu ein ebener/kegeliger
        # Grund)
        radien, andere, alle = set(), False, []
        for f in m["faces"]:
            fk = faces.FindKey(f)
            z_ = _zylinder(fk)
            if z_ is not None and abs(z_.Axis().Direction().Z()) < 0.99:
                radien.add(round(z_.Radius(), 2))
                alle.append(z_)
            elif durch or not (_ebene(fk) is not None or
                               BRepAdaptor_Surface(TopoDS.Face(fk)).GetType() == GeomAbs_Cone):
                andere = True
        rund = (None, round(2 * radien.pop(), 2)) if len(radien) == 1 and not andere and gleiche_achse(alle) else None
        if rund:
            # nur ein Teil des Kreises (Ausschnitt Ø24 über den Schlitz der Halfenschiene, je Lippe ein Bogen,
            # Supportpaket 03.12.2026): keine Bohrung, sondern Ausschnitt mit den echten Kanten (Mitte der Bohrung
            # läge im Schlitz, das Hüllmaß der Kanten nicht)
            e_ = max(bb_ausdehnung(kanten))
            if e_ < 0.9 * rund[1]:
                rund = None
        if not durch:
            m["art"] = "G"
            t.gravur += laenge
            t.gravur_konturen += len(zg)
            d = dict(durchgehend=False, z=round((gz0 + gz1) / 2 - zmin, 2), winkel=None, u=None, seite=None,
                     schnittlaenge=round(laenge, 2))
            if rund:
                d.update(art="Sackbohrung", durchmesser=rund[1], hinweis="nicht durchgehend, mit dem Laser nicht "
                         "herstellbar")
                t.hinweise.append(f"Sackbohrung Ø{rund[1]:g} gefunden (nicht laserbar), prüfen")
            else:
                d.update(art="Gravur", hinweis="nicht durchgehend (Markierung/Vertiefung), nicht im Schneidweg")
            liste.append(d)
            continue
        schnitt = laenge / 2
        einstiche = (len(zg) + 1) // 2
        if gz0 - zmin < TOL_Z:
            m["art"] = "EA"
            t.ende_a += schnitt
            t.ende_a_gerade = gz1 - zmin < TOL_Z
        elif zmax - gz1 < TOL_Z:
            m["art"] = "EB"
            t.ende_b += schnitt
            t.ende_b_gerade = zmax - gz0 < TOL_Z
        else:
            m["art"] = "K"
            ba = bohrung_art([faces.FindKey(f) for f in m["faces"]], kanten)
            if ba:      # Senkung bzw. Fließloch (wie bei geschlossenen Rohren, siehe bohrung_art)
                art_, dm, aussen = ba
                d = dict(durchgehend=True, z=round((gz0 + gz1) / 2 - zmin, 2), winkel=None, u=None, seite=None,
                         art=art_, durchmesser=dm, querlage=quer_lage(bb))
                if art_ == "Gewinde":       # ausmodelliertes Gewinde: Laser schneidet das Kernloch
                    schnitt = math.pi * dm
                    t.innen += schnitt
                    t.innen_konturen += 1
                    t.konturen += 1
                    t.innen_liste.append((dm, schnitt))
                    bohrungen[dm] = bohrungen.get(dm, 0) + 1
                    d.update(art="Bohrung", gewinde=gewinde_aus_nenn(aussen, dm), gewinde_aussen=aussen,
                             schnittlaenge=round(schnitt, 2), huellmass=dm,
                             hinweis="Gewinde im Modell: Laser schneidet das Kernloch")
                elif art_ == "Senkung":
                    schnitt = math.pi * dm
                    t.innen += schnitt
                    t.innen_konturen += 1
                    t.konturen += 1
                    t.innen_liste.append((dm, schnitt))
                    t.senkungen[(dm, aussen)] = t.senkungen.get((dm, aussen), 0) + 1
                    d.update(senk_durchmesser=aussen, schnittlaenge=round(schnitt, 2), huellmass=dm,
                             hinweis="Laser schneidet die Bohrung, Senkung ist Nacharbeit")
                    if kegel_durch_wand([faces.FindKey(f) for f in m["faces"]]):
                        d.update(schweissfase=True, hinweis=SCHWEISSFASE_HINWEIS)
                else:
                    t.fliessloecher[dm] = t.fliessloecher.get(dm, 0) + 1
                    d.update(kragen_durchmesser=aussen, schnittlaenge=0.0,
                             hinweis="Fließlochbohrung (Flowdrill): nicht im Schneidweg")
                liste.append(d)
                continue
            t.innen += schnitt
            t.innen_konturen += einstiche
            mn, mx = bb.CornerMin(), bb.CornerMax()
            dz = mx.Z() - mn.Z()
            quer = max(mx.X() - mn.X(), mx.Y() - mn.Y())
            d = dict(durchgehend=True, z=round((gz0 + gz1) / 2 - zmin, 2), winkel=None, u=None, seite=None,
                     schnittlaenge=round(schnitt, 2), querlage=quer_lage(bb))
            if rund and alle and nm:
                # Schräglage der Zylinderachse gegen die Wandnormale wie bei geschlossenen Profilen: ein schräg
                # gebohrtes Loch hat einen längeren (elliptischen) Rand
                ad = alle[0].Axis().Direction()
                c_ = max(abs(ad.X() * n_[0] + ad.Y() * n_[1] + ad.Z() * n_[2]) for n_ in nm)
                sr_ = math.degrees(math.acos(min(1.0, c_)))
            else:
                sr_ = 0.0
            if rund and (sr_ >= BOHRUNG_SCHRAEG_MAX or
                         schnitt > BOHRUNG_UMFANG_MAX * math.pi * rund[1] / math.cos(math.radians(sr_))):
                d["hinweis"] = (f"Zylinderfläche Ø{rund[1]:g}, Schnitt {schnitt:.1f} mm statt π·Ø: keine Bohrung, "
                                f"Kontur wie in der STEP").replace(".", ",")
                rund = None             # Zylinderwand, aber kein Loch (G4, RP04): Ausschnitt mit Umriss
            if rund:
                bohrungen[rund[1]] = bohrungen.get(rund[1], 0) + 1
                d.update(art="Bohrung", durchmesser=rund[1], huellmass=rund[1])
                t.innen_liste.append((rund[1], schnitt))
            else:
                # Maße in der Wandebene: entlang der Achse (dz) und quer dazu; die Wanddicke steckt mit im Hüllmaß
                d.update(art="Ausschnitt", laenge=round(max(dz, quer), 2), breite=round(min(dz, quer), 2),
                         huellmass=round(max(dz, quer), 2), richtung=90.0 if dz >= quer else 0.0)   # 90° = längs
                d["zuege"] = _zuege_xyz(kanten, qcx, qcy, zmin)
                t.innen_liste.append((max(dz, quer), schnitt))
            liste.append(d)
        if m["art"] in enden:
            enden[m["art"]][0] += [faces.FindKey(f) for f in m["faces"]]
            enden[m["art"]][1] += schnitt
            enden[m["art"]][2] += kanten
        t.konturen += einstiche
    # Schneidweg-Bilanz wie bei geschlossenen Rohren (Plan Phase 2, H2): jede Schnittkante gehört zu genau einer Kontur
    try:
        t.bilanz = _schneidweg_bilanz(kanten_info, art, liste, enden)
    except Exception as e_:     # noqa: BLE001 – Prüfung darf die Messung nie stören: Grund steht im Hinweis
        t.bilanz = dict(ok=None, fehler=f"{type(e_).__name__}: {e_}")
    _bilanz_melden(t)
    kopf = []
    for art_, name, z in (("EA", "Ende A", 0.0), ("EB", "Ende B", t.laenge)):
        fl, lg, kt = enden[art_]
        e = _endform(fl, lg, ende=art_[1]) if fl else dict(form="nicht erkannt", gehrung=None, um_x=None,
                                                         um_y=None, richtung=None, schnittlaenge=0.0)
        e["huellmass"] = _ende_huellmass(_punkte_kanten(kt)) if kt else None
        setattr(t, "ende_a_huelle" if art_ == "EA" else "ende_b_huelle", e["huellmass"] or 0.0)
        if e.get("form") == "komplex" and kt:      # z. B. Ausklinkung am Ende: echte Kanten für die Skizze
            e["zuege"] = _zuege_xyz(kt, qcx, qcy, zmin)
        try:
            e["pruefung"] = ende_pruefen(e, kt, None)       # offenes Profil: ohne Klassenvergleich der Topologie
        except Exception as fehler_:  # noqa: BLE001 – Prüfung darf die Messung nie stören
            e["pruefung"] = dict(vertrauen=None, gruende=[f"Prüfung fehlgeschlagen: {type(fehler_).__name__}"])
        kopf.append(dict(art=name, durchgehend=True, z=round(z, 2), winkel=None, u=None, seite=None, **e))
    kopf[0]["querschnitt"] = querschnitt        # Umriss von Ende A aus (x, y um die Mitte), zu "querlage" der Konturen
    _dicken_setzen(t, kopf, liste, s_aussen, s_aussen,
                   lambda d: (d["querlage"]["x"] + qcx, d["querlage"]["y"] + qcy) if d.get("querlage") else None)
    t.konturen_liste = kopf + sorted(liste, key=lambda d: d["z"])
    _enden_sicherheit(t, kopf)
    t.bohrungen = dict(sorted(bohrungen.items()))
    t.schneidweg = t.ende_a + t.ende_b + t.innen
    t.sicherheit["konturen"] = "wahrscheinlich" if any(
        d["art"] == "Ausschnitt" or d.get("form") in ("komplex", "nicht erkannt") for d in t.konturen_liste) \
        else "sicher"
    kennung = linien_kennung(t.konturen_liste, liste, enden)
    kanten_katalog(t, kanten_info, faces, art, kennung, zmin, netz)
    if netz:
        art_flaeche = dict(art)
        for m in merkmale.values():
            for f in m["faces"]:
                art_flaeche[f] = m.get("art", "K")
        t.netz = dreiecksnetz(lok, faces, art_flaeche, [(m.get("art", "K"), m["kanten"]) for m in merkmale.values()],
                              zmin, max(t.abm_a, t.abm_b), kennung=kennung)
        t._lk_liste = list(t.konturen_liste)     # Bezug der Nummern in netz['lk'] (step_messen.kontur_kennung)
        if t._kanten_detail is not None:
            t.netz["ka"] = t._kanten_detail
    return t


def _innen_liegend(innen, aussen):
    """True, wenn der Hüllquader von innen in dem von aussen liegt (Hohlprofil). Zwei nebeneinanderliegende
    Konturen (z. B. U-Profil im Schnitt durch eine Stegbohrung) sind kein Hohlprofil."""
    bi, ba = Bnd_Box(), Bnd_Box()
    BRepBndLib.AddOptimal_s(innen, bi, False, False)
    BRepBndLib.AddOptimal_s(aussen, ba, False, False)
    return (ba.CornerMin().X() < bi.CornerMin().X() and bi.CornerMax().X() < ba.CornerMax().X() and
            ba.CornerMin().Y() < bi.CornerMin().Y() and bi.CornerMax().Y() < ba.CornerMax().Y())


def _rp_erkennen(t, bx, by):
    """RP-Profil (Rohr mit Anschlag aus doppeltem Blech) per Fingerabdruck aus der Bibliothek rp_profile.json: Maße,
    Fläche, Konturlänge und Kammern. Trifft eins, bekommt das Teil Form, Profil-ID und Maße der Bibliothek (A = Breite,
    B = Höhe); mehrere gleiche stehen im Hinweis. Ergebnis: Profil-ID oder None."""
    treffer = rp_profile.erkennen(bx, by, t.flaeche, t.kontur_umfang, t.kammern, t.wandstaerke,
                                  rp_profile.bibliothek())
    if not treffer:
        return None
    e = rp_profile.bibliothek()[treffer[0]]
    t.profilform, t.normprofil, t.abm_a, t.abm_b = rp_profile.FORM, treffer[0], e["breite"], e["hoehe"]
    if len(treffer) > 1:
        t.hinweise.append(f"RP-Profil {treffer[0]} erkannt, gleicher Querschnitt: {', '.join(treffer[1:4])} "
                          "(Profil-ID prüfen)")
    return treffer[0]


def _abwicklungskern_an():
    """Abwicklungskern eingeschaltet (Modus an oder vergleich, step_abwicklungskern.MODUS)."""
    import step_abwicklungskern as ak
    return ak.neu_aktiv()


# Ende A aus der Geometrie (Auftrag STEP-Enden, Patrick 29.11.2026 „Freigeben wie empfohlen“): bisher lag Ende A am
# Ende mit der kleineren Koordinate in der Datei (_achse_grob/step_abwicklungskern.achse: größter Achsanteil positiv);
# im Rotationstest (54 Prüf-STEPs × 4 Lagen) waren bei Teilen mit verschiedenen Enden 23 von 52 Lagen vertauscht.
# Modus geometrie: das aufwändigere Ende ist Ende A, das einfachere Ende B (der Abschnittsschnitt, mit dem die Maschine
# das Teil von der Stange trennt, wenden.klemmt). Vergleich je Ende: 1. Klasse (0 gerade, 1 eine schräge Ebene,
# 2 sonst), 2. Fläche der Endflächen, 3. Schwerpunkt (Merkmale nehmen Werkstoff weg: Seite mit mehr Merkmalen = A);
# erst bei völligem Gleichstand bleibt die Dateilage. Nur die Richtung der Achse dreht sich, Teil und Konturen bleiben
# genau wie in der STEP. Im selben Modus ist beim Rundrohr jede ebene Schräge eine Gehrung mit Richtung (bisher je nach
# Lage in der Datei „Schrägschnitt zweiachsig“, weil die Neigung an der obersten Stelle der Datei zerlegt wurde).
ENDE_A_MODI = ("datei", "geometrie", "umgekehrt")   # umgekehrt: Ende A/B von Hand getauscht (Editor)
ENDE_A_START = os.environ.get("RL_ENDE_A") if os.environ.get("RL_ENDE_A") in ENDE_A_MODI else "datei"
ENDE_A = ENDE_A_START
ENDE_A_TOL = 0.05       # mm: Fläche berührt das Ende
ENDE_A_GLEICH = 1e-4    # relativ: Flächen der Enden gelten als gleich
ENDE_A_SCHWERPUNKT = 1e-6   # Anteil der Länge: Schwerpunkt gilt als mittig (eine Bohrung Ø9 in QR40x3 × 2150 mm, 75 mm
#                             neben der Mitte, verschiebt ihn um 0,015 mm = 7e-6 der Länge; Rechengenauigkeit ~1e-9)
ENDE_WAND = 0.5         # Längsfläche über mehr als diesen Anteil der Länge: ihre Trägerfläche ist eine Wand


_WERTUNG_ZULETZT = []      # [(lok, zmin, zmax, Ergebnis)]: Wendeprüfung und Endprüfung werten dasselbe lok


def ende_a_wertung(lok, zmin, zmax):
    """Wertung der beiden Enden im Rohrsystem lok (Z = Achse, Ende A bei zmin): ((Klasse, Fläche) A, (…) B).
    Endmerkmal = zusammenhängende Flächen ab dem Ende, ohne Wände (Längsflächen über mehr als KURZ der Länge); eine
    Bohrung nahe dem Ende hängt nicht daran und zählt nicht. Dasselbe lok (gleiches Objekt, gleiche Grenzen) wird nur
    einmal gewertet: mit Ende A = geometrie rechnete die Messung die Wertung zweimal (Wenden und Endprüfung)."""
    for l_, a_, b_, erg in _WERTUNG_ZULETZT:
        if l_ is lok and a_ == zmin and b_ == zmax:
            ZAEHLER["ablage_treffer"] = ZAEHLER.get("ablage_treffer", 0) + 1
            return erg
    erg = _ende_a_wertung(lok, zmin, zmax)
    _WERTUNG_ZULETZT[:] = [(lok, zmin, zmax, erg)]
    return erg


def _ende_a_wertung(lok, zmin, zmax):
    import step_abwicklungskern as ak
    laenge = max(zmax - zmin, 1e-9)
    z_ = gp_Dir(0, 0, 1)
    fmap = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(lok, TopAbs_FACE, fmap)
    def flaeche_kennung(typ, geo):
        """Trägerfläche ohne Begrenzung: Ebene (Richtung, Abstand) bzw. Zylinder (Achse, Radius, Achslage)."""
        if typ == "E":
            n = geo.Axis().Direction()
            k = ak._richtung_key(n)
            q = geo.Location()
            return ("E", k, round((q.X() * k[0] + q.Y() * k[1] + q.Z() * k[2]), 3))
        if typ == "Z":
            a, q = geo.Axis().Direction(), geo.Location()
            t_ = q.X() * a.X() + q.Y() * a.Y() + q.Z() * a.Z()
            return ("Z", ak._richtung_key(a), round(geo.Radius(), 3),
                    tuple(round(c, 2) + 0.0 for c in (q.X() - t_ * a.X(), q.Y() - t_ * a.Y(), q.Z() - t_ * a.Z())))
        return None
    roh, waende = {}, {}
    for i in range(1, fmap.Extent() + 1):
        f = fmap.FindKey(i)
        b = Bnd_Box()
        BRepBndLib.Add_s(f, b, False)
        if b.IsVoid():
            continue
        typ, geo = ak.analytisch(f)
        d = geo if typ == "X" else geo.Axis().Direction() if geo is not None else None
        z0, z1 = b.CornerMin().Z(), b.CornerMax().Z()
        laengs = d is not None and ak._laengs(typ, d, z_)
        kenn = flaeche_kennung(typ, geo) if laengs else None
        if laengs and kenn:
            waende[kenn] = waende.get(kenn, 0.0) + z1 - z0
        if laengs and z1 - z0 > ak.KURZ * laenge and not kenn:
            continue
        roh[i] = (z0, z1, typ, d, _flaeche(f), laengs, kenn, geo)
    # Wände = Trägerflächen, deren Längsflächen zusammen mehr als die halbe Länge überdecken; jede Längsfläche darauf gehört zur Wand
    # (auch das Mantelstück zwischen Ende und Fenster). Eine längere Längsfläche, die auf keiner Wand liegt (Stufe am
    # Ende, Flanke einer tiefen Ausklinkung), gehört zum Endmerkmal (Sonderkonturen-Test 29.11.2026)
    waende = {k for k, z in waende.items() if z > ENDE_WAND * laenge}
    info = {i: v[:6] + (v[7],) for i, v in roh.items() if not (v[5] and v[6] in waende)}
    kf = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(lok, TopAbs_EDGE, TopAbs_FACE, kf)
    nachbarn = {i: set() for i in info}
    for k in range(1, kf.Extent() + 1):
        fi = [fmap.FindIndex(f) for f in kf.FindFromIndex(k)]
        fi = [i for i in fi if i in info]
        for i in fi:
            nachbarn[i].update(j for j in fi if j != i)

    def merkmal(start):
        gesehen, offen = set(start), list(start)
        while offen:
            for j in nachbarn[offen.pop()]:
                if j not in gesehen:
                    gesehen.add(j)
                    offen.append(j)
        return gesehen

    def wertung(ids):
        """Klasse: 0 = alle Querflächen in einer Ebene senkrecht zur Achse, 1 = alle in einer schrägen Ebene,
        2 = sonst (mehrere Ebenen, gekrümmt, Ausklinkung mit Wänden); Fläche = Summe aller Flächen des Endes."""
        if not ids:
            return (0, 0.0)
        ebenen = set()
        klasse = None
        for i in ids:
            _, _, typ, d, _, laengs, geo = info[i]
            if laengs or typ != "E" or d is None:
                klasse = 2
                break
            k = ak._richtung_key(d)
            q = geo.Location()
            ebenen.add((k, round(q.X() * k[0] + q.Y() * k[1] + q.Z() * k[2], 2)))
        if klasse is None:
            if len(ebenen) > 1:
                klasse = 2
            else:
                (k, _), = ebenen
                klasse = 0 if abs(abs(k[2]) - 1) < 1e-6 else 1
        return (klasse, sum(info[i][4] for i in ids))
    a = merkmal([i for i, v in info.items() if v[0] <= zmin + ENDE_A_TOL])
    b = merkmal([i for i, v in info.items() if v[1] >= zmax - ENDE_A_TOL])
    return wertung(a), wertung(b)


def ende_a_umdrehen(lok, zmin, zmax):
    """True, wenn im Modus geometrie Ende B (zmax) das aufwändigere Ende ist und die Achse umgedreht werden muss;
    im Modus umgekehrt (Ende A/B im Editor getauscht, Patrick 29.11.2026) genau andersherum."""
    if ENDE_A not in ("geometrie", "umgekehrt") or zmax - zmin <= 0:
        return False
    return _ende_b_aufwaendiger(lok, zmin, zmax) != (ENDE_A == "umgekehrt")


def _ende_b_aufwaendiger(lok, zmin, zmax):
    (ka, fa), (kb, fb) = ende_a_wertung(lok, zmin, zmax)
    if ka != kb:
        return kb > ka
    if abs(fa - fb) > ENDE_A_GLEICH * max(fa, fb, 1e-9):
        return fb > fa
    p = GProp_GProps()
    BRepGProp.VolumeProperties_s(lok, p)
    zc = p.CentreOfMass().Z()
    mitte = (zmin + zmax) / 2
    if abs(zc - mitte) > ENDE_A_SCHWERPUNKT * (zmax - zmin):
        return zc < mitte       # Schwerpunkt Richtung Ende B = mehr Merkmale an Ende A
    return False


def _umgedreht(ax3):
    """Dasselbe Rohrsystem mit umgekehrter Achse (Ursprung und X bleiben, Y kehrt sich um: Drehung 180° um X)."""
    return gp_Ax3(ax3.Location(), ax3.Direction().Reversed(), ax3.XDirection())


def _profil_messen(solid, datei="", koerper=1, netz=False, quer=None):
    """Messung als gerades Profil (Rohr, offenes Profil, Flachstahl) mit konstantem Querschnitt. quer: Körper, aus dem
    Lage und Querschnitt kommen (gleiche Lage wie solid, z. B. das geschlossene Rohr zu einem Rohr mit großem
    Fenster, step_offenes_rohr); Konturen und Enden immer aus solid.
    Lage und Querschnitt: bisher über viele ebene Schnitte (_lage, suche) oder mit dem Abwicklungskern aus der
    Flächenparametrisierung und der Merkmalskarte (step_abwicklungskern, Modus aus/vergleich/an, Rückfall
    automatisch)."""
    import step_abwicklungskern as ak
    if ak.MODUS == "aus":
        return _profil_messen_kern(solid, datei, koerper, netz, quer)
    uhr = time.perf_counter()
    vorgabe, grund = ak.profil_vorgabe(quer if quer is not None else solid)
    eintrag = dict(datei=datei, koerper=koerper, quer=quer is not None, lage_s=round(time.perf_counter() - uhr, 4))
    if ak.MODUS == "an" or vorgabe is None:
        t = _profil_messen_kern(solid, datei, koerper, netz, quer, vorgabe) if vorgabe else None
        if t is not None and t.profilform:
            # Selbstprüfung (Plan 2.0, N1): Gegenproben aus den Flächen, sonst Rückfall
            vertrauen, befunde = ak.gegenproben(t, vorgabe[1], vorgabe[0], quer is not None)
            eintrag["vertrauen"] = vertrauen
            if not vertrauen:
                grund = "Gegenprobe: " + ", ".join(n for n, ok, _ in befunde if not ok)
                eintrag["befunde"] = [x for n, ok, x in befunde if not ok]
                t = None
        if t is not None and t.profilform:
            eintrag.update(methode="abwicklung", gesamt_s=round(time.perf_counter() - uhr, 4))
            if ak.stichprobe(datei, koerper):
                # Dauer-Vergleich (N1): zusätzlich bisher rechnen; bei Abweichung gilt die bisherige Rechnung
                uhr = time.perf_counter()
                t_alt = _profil_messen_kern(solid, datei, koerper, netz, quer)
                eintrag["bisher_s"] = round(time.perf_counter() - uhr, 4)
                u = ak.vergleichen(t_alt, t)
                eintrag.update(stichprobe=True, gleich=not u,
                               unterschiede=[[n, repr(x)[:120], repr(y)[:120]] for n, x, y in u])
                if u:
                    t = t_alt
        else:
            eintrag.update(methode="bisher", grund=grund or "Abwicklung ohne Profil",
                           neu_s=round(time.perf_counter() - uhr, 4))
            uhr = time.perf_counter()
            t = _profil_messen_kern(solid, datei, koerper, netz, quer)
            eintrag["bisher_s"] = round(time.perf_counter() - uhr, 4)
        ak.PROTOKOLL.append(eintrag)
        return t
    # Vergleich: beide rechnen, das bisherige Ergebnis gilt
    t_neu = ak.neu_rechnen(_profil_messen_kern, solid, datei, koerper, netz, quer, vorgabe)
    eintrag["neu_s"] = round(time.perf_counter() - uhr, 4)
    if t_neu is not None and t_neu.profilform:
        eintrag["vertrauen"] = ak.gegenproben(t_neu, vorgabe[1], vorgabe[0], quer is not None)[0]
    uhr = time.perf_counter()
    t = _profil_messen_kern(solid, datei, koerper, netz, quer)
    eintrag["bisher_s"] = round(time.perf_counter() - uhr, 4)
    u = ak.vergleichen(t, t_neu)
    eintrag.update(methode="vergleich", gleich=not u, unterschiede=[[n, repr(x)[:120], repr(y)[:120]] for n, x, y in u])
    ak.PROTOKOLL.append(eintrag)
    return t


def _profil_messen_kern(solid, datei="", koerper=1, netz=False, quer=None, vorgabe=None):
    """_profil_messen; vorgabe = (ax3, info) aus step_abwicklungskern.profil_vorgabe: Lage und Querschnittslagen
    stehen fest, statt sie über viele Schnitte zu suchen."""
    t = Teil(datei=datei, koerper=koerper)
    if vorgabe is None:
        ax3, regel = _lage(quer if quer is not None else solid)
    else:
        ax3, regel = vorgabe[0], vorgabe[1]["zs"]
    zs_vorgabe = list(vorgabe[1]["zs"]) if vorgabe is not None else []
    lok = _transformiere(solid, ax3)
    lok_q = _transformiere(quer, ax3) if quer is not None else lok

    zmin, zmax = _z_bereich(lok)
    if ende_a_umdrehen(lok, zmin, zmax):
        # Ende A = aufwändigeres Ende (ENDE_A geometrie): Achse umdrehen, Querschnittslagen spiegeln
        ax3 = _umgedreht(ax3)
        zs_vorgabe = [-z for z in zs_vorgabe]
        lok = _transformiere(solid, ax3)
        lok_q = _transformiere(quer, ax3) if quer is not None else lok
        zmin, zmax = _z_bereich(lok)
    t.laenge = zmax - zmin
    d, p = ax3.Direction(), _global(ax3, 0, 0, zmin)
    t.achse_global = (d.X(), d.Y(), d.Z())
    t.ende_a_global = (p.X(), p.Y(), p.Z())
    x = ax3.XDirection()
    t.x_global = (x.X(), x.Y(), x.Z())

    # Querschnitt: Lage mit größter Netto-Fläche, zuerst als Hohlprofil (genau 2 Konturen: außen/innen), sonst mit
    # einer Kontur (U, L, C, Flach …). Bis zu 49 Lagen über die ganze Länge, damit auch lange Ausschnitte umgangen
    # werden; krumme Anteile, damit die Ebene nicht genau auf einer Merkmalskante liegt. Von der Mitte nach außen;
    # sobald drei Lagen den größten Querschnitt zeigen, ist er gefunden (ein Schnitt durch ein Merkmal hat weniger
    # Fläche oder mehr Konturen). Die drei Lagen dienen auch als Messstellen der Wandstärke.
    # Gleich heißt bis auf QUER_GLEICH genau: eine flache Gravur (0,3 mm tief) nimmt dem Querschnitt nur ~0,1 %; bei
    # langer Schrift trifft fast jede Lage ein Zeichen, und die Außenkontur mit Kerbe machte die ganze Wand zur
    # Schnittfläche (Patrick 29.10.2026: große Gravur, Stecknasen vorne/hinten -> halbes Teil weggeschnitten). Nur wenn
    # keine zwei Lagen so genau gleich sind (Freiformflächen), zählen Lagen bis 0,1 % daneben. Vor dem Abbruch immer
    # auch vier Lagen über die Länge verteilt: ist dort eine bis QUER_GRAVUR größer (eine Gravur mit gleich tiefen
    # Kerben über die halbe Länge gäbe in der Mitte drei gleiche Lagen), wird weiter gesucht. Viel größer (tiefe Tasche
    # über die Mitte, B08) bleibt es beim Querschnitt der Mitte wie bisher.
    schnitte = {}   # z -> Schnitt: suche(2), suche(3 … 6) und suche(1) schneiden dieselben Lagen (Grab.STEP: 2.464
    #                 Schnitte, 840 verschieden; Messung 10.11.2026); nur innerhalb dieser Suche gemerkt

    def suche(n_konturen):
        mitte, probe, rest = [], [], [(i + 0.37) / 50 for i in range(1, 49)]
        verteilt = [min(rest, key=lambda a: abs(a - v)) for v in (0.13, 0.33, 0.67, 0.87)]
        reihe = verteilt + [0.5037] + sorted((a for a in rest if a not in verteilt), key=lambda a: abs(a - 0.5037))
        fertig = False
        for anteil in reihe:
            z = zmin + anteil * t.laenge
            if z not in schnitte or not SCHNITTE_MERKEN:
                schnitte[z] = _schnitt(lok_q, z)
            ws = schnitte[z]
            if len(ws) != n_konturen or n_konturen >= 2 and not all(_innen_liegend(w[1], ws[0][1]) for w in ws[1:]):
                continue
            (probe if anteil in verteilt else mitte).append((ws[0][0] - sum(w[0] for w in ws[1:]), z, ws))
            if not mitte:
                continue
            gr = max(lg[0] for lg in mitte)
            veto = any(gr * (1 + QUER_GLEICH) < lg[0] <= gr * (1 + QUER_GRAVUR) for lg in probe)
            if not veto and sum(1 for lg in mitte if lg[0] >= gr * (1 - QUER_GLEICH)) >= 3:
                fertig = True
                break
        lagen = mitte if fertig else mitte + probe
        if not lagen:
            return None, []
        best = max(lagen, key=lambda lg: lg[0])
        passend = [(z, ws) for n, z, ws in lagen if n >= best[0] * (1 - QUER_GLEICH)]
        if len(passend) < 2:
            passend = [(z, ws) for n, z, ws in lagen if n >= best[0] * 0.999]
        passend.sort(key=lambda p: p[0] != best[1])        # die Lage von best zuerst
        return best, passend

    def vorgegeben():
        """Querschnitte an den Lagen der Merkmalskarte (Abwicklungskern): alle frei von Merkmalen und gleich."""
        lagen = []
        for z in zs_vorgabe:
            ws = _schnitt(lok_q, z)
            if not ws or len(ws) > 6:
                return None, [], False
            lagen.append((ws[0][0] - sum(w[0] for w in ws[1:]), z, ws))
        best = max(lagen, key=lambda lg: lg[0])
        n = len(best[2])
        if any(len(lg[2]) != n for lg in lagen) or \
                n >= 2 and not all(_innen_liegend(w[1], lg[2][0][1]) for lg in lagen for w in lg[2][1:]):
            return None, [], False
        passend = [(z, ws) for n_, z, ws in lagen if n_ >= best[0] * (1 - QUER_GLEICH)]
        passend.sort(key=lambda p: p[0] != best[1])
        return best, passend, n >= 2

    t.sicherheit["achse"] = t.sicherheit["laenge"] = \
        "sicher" if len(regel) >= 3 else "wahrscheinlich" if len(regel) == 2 else "unsicher"
    if vorgabe is not None:
        best, passend, hohl = vorgegeben()
        if best is None:
            return t            # Rückfall in _profil_messen (kein Profil)
    else:
        best, passend = suche(2)
        for n in range(3, 7):           # Mehrkammerprofil: mehrere Innenkonturen in der Außenkontur
            if best is not None:
                break
            best, passend = suche(n)
        hohl = best is not None
        if not hohl:
            best, passend = suche(1)
    if best is None:
        t.hinweise.append("Kein Profilquerschnitt gefunden (Querschnitt nicht über die Länge gleich?)")
        t.sicherheit.update(achse="unsicher", laenge="unsicher", profil="unsicher")
        return t
    t.flaeche, z0, ws = best
    aussen = ws[0][1]
    wb = Bnd_Box()
    BRepBndLib.AddOptimal_s(aussen, wb, False, False)
    x0, y0, x1, y1 = wb.CornerMin().X(), wb.CornerMin().Y(), wb.CornerMax().X(), wb.CornerMax().Y()
    bx, by = x1 - x0, y1 - y0
    a, b = max(bx, by), min(bx, by)

    if not hohl:
        return _offen_auswerten(t, lok, aussen, passend, x0, y0, x1, y1, zmin, netz)

    # nur am gezeichneten Hohlprofil; ein offenes Profil, das aus einem Rohr gemessen wird (quer), liegt immer in der
    # Ebene der Innenwand seines Rohrs (K07)
    lok, n_null = _null_schnitte(lok, ws, zmin, zmax, NULL_AUFMASS) if quer is None else (lok, 0)
    if n_null and NULL_AUFMASS > 0:
        mm = f"{NULL_AUFMASS:g}".replace(".", ",")
        t.hinweise.append(f"{NULL_HINWEIS}: {n_null} Schnittfläche(n) genau in der Ebene der Innenwand, mit {mm} mm "
                          "Aufmaß gemessen (bewusst abweichend von der STEP, Einstellung „Schnitt auf 0: Aufmaß“)")
    elif n_null:
        t.hinweise.append(f"{NULL_HINWEIS}: {n_null} Schnittfläche(n) genau in der Ebene der Innenwand (Kante läuft "
                          "an der Innenseite entlang). Vorschlag: 0,1 mm Aufmaß (Einstellung „Schnitt auf 0: Aufmaß“)")
    innen = ws[1][1]
    s_aussen, s_innen = _strecken(aussen), [s for w in ws[1:] for s in _strecken(w[1])]
    t.wandstaerke = min(_wandstaerke(aussen, w[1], s_aussen, _strecken(w[1]), z0) for w in ws[1:])
    t.kammern = len(ws) - 1
    t.kontur_umfang = _draht_laenge(aussen)
    innen_umfang = sum(_draht_laenge(w[1]) for w in ws[1:])
    ib = Bnd_Box()
    BRepBndLib.AddOptimal_s(innen, ib, False, False)
    ia, ibb = ib.CornerMax().X() - ib.CornerMin().X(), ib.CornerMax().Y() - ib.CornerMin().Y()

    # Profilform aus der Außenkontur (Ecken/Kreise können je nach CAD als Kreis, Ellipse, Spline oder Freiform-
    # kurve kommen, darum geometrisch statt über Kurventypen)
    form = _profilform(aussen, bx, by) if t.kammern == 1 else "Mehrkammer"
    t.sicherheit["profil"] = "sicher"
    rp = _rp_erkennen(t, bx, by) if form not in ("Kreis", "Rechteck") else None
    if rp:
        pass
    elif form == "Kreis" and a - b < 0.1:
        t.profilform, t.abm_a, t.innen_a = "Rundrohr", (a + b) / 2, (ia + ibb) / 2
    elif form == "Rechteck" and a - b < 0.1:
        t.profilform, t.abm_a, t.innen_a, t.innen_b = "Quadratrohr", (a + b) / 2, max(ia, ibb), min(ia, ibb)
    elif form == "Rechteck":
        t.profilform, t.abm_a, t.abm_b, t.innen_a, t.innen_b = "Rechteckrohr", a, b, max(ia, ibb), min(ia, ibb)
    elif t.kammern == 1 and _ovalform(ws[0][0], t.kontur_umfang, a, b, ia, ibb):
        # Ovalrohr (Importengine 20.11.2026): Flachoval, Halbflachoval, Elliptisch über Fläche und Umfang der
        # Außenkontur; Wand wie in den Stammdaten (innen um 2 × Wand kleiner, ovalprofile.py)
        t.profilform = _ovalform(ws[0][0], t.kontur_umfang, a, b, ia, ibb)
        t.abm_a, t.abm_b, t.innen_a, t.innen_b = a, b, max(ia, ibb), min(ia, ibb)
    else:
        t.profilform, t.abm_a, t.abm_b, t.innen_a, t.innen_b = "Sonderprofil", a, b, max(ia, ibb), min(ia, ibb)
        vieleck = _vieleck(aussen) if t.kammern == 1 else None
        if vieleck:     # AA-08 (Algorithmus 2.0 Paket 1): regelmäßiges Vieleckrohr benennen, Maße/Schneidweg wie STEP
            n, sw_, kante = vieleck
            t._vieleck = vieleck    # Q2 (E-4): am Ende der Messung ggf. Profilform Vieleckrohr (_vieleckrohr_benennen)
            t.hinweise.append(f"Vieleckrohr erkannt: {n}-kant, Schlüsselweite {_mm(sw_)} mm, Seite {_mm(kante)} mm, "
                              f"Wand {_mm(t.wandstaerke)} mm – kein Stammdatenprofil: Profil anlegen bzw. wählen und "
                              "Fläche prüfen (Schneidweg und Konturen wie STEP)")
        else:
            t.hinweise.append(f"Mehrkammerprofil ({t.kammern} Kammern): Profil nicht erkannt, Fläche manuell prüfen"
                              if t.kammern > 1 else "Profil nicht erkannt, Fläche manuell prüfen")
        t.sicherheit["profil"] = "unsicher"

    # Wandstärke an mehreren Stellen (je Querschnittslage mehrere Messstellen) und Gegenprobe
    for z, wsz in passend:
        t.wand_messungen += _wand_messungen(wsz, form == "Kreis", z - zmin)
    _wand_gerade_seiten(t, form, rp, s_aussen, s_innen, (x0 + x1) / 2, (y0 + y1) / 2, bx / 2, by / 2)
    werte = [m[3] for m in t.wand_messungen] + [t.wandstaerke]
    if rp:      # RP-Profil: am Anschlag liegt das Blech doppelt (2 × Wand), das ist keine ungleiche Wand
        werte = [w for w in werte if abs(w - 2 * t.wandstaerke) > TOL_WAND_GLEICH] or [t.wandstaerke]
    if max(werte) - min(werte) > TOL_WAND_GLEICH:
        t.sicherheit["wandstaerke"] = "unsicher"
        t.hinweise.append(f"Wandstärke nicht einheitlich: {min(werte):.2f} bis {max(werte):.2f} mm an "
                          f"{len(werte)} Messstellen, Profil prüfen")
    else:
        t.sicherheit["wandstaerke"] = "sicher" if len(t.wand_messungen) >= 4 else "wahrscheinlich"

    # Wandflächen bestimmen: alle Punkte der Fläche liegen (in Z projiziert) auf Außen- bzw. Innenkontur
    def punkte(face):
        pts = [BRep_Tool.Pnt_s(TopoDS.Vertex(v)) for v in _liste(face, TopAbs_VERTEX)]
        for e in _liste(face, TopAbs_EDGE):
            c = BRepAdaptor_Curve(TopoDS.Edge(e))
            for u in (0.25, 0.5, 0.75):
                pts.append(c.Value(c.FirstParameter() + u * (c.LastParameter() - c.FirstParameter())))
        return pts

    def auf(pts, strecken):
        return all(_nah_zug(p.X(), p.Y(), strecken, TOL_WAND) for p in pts)

    faces = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(lok, TopAbs_FACE, faces)
    art = {}   # Index -> "A" außen, "I" innen, "S" Schnitt
    flaeche_art = {"A": 0.0, "I": 0.0, "S": 0.0}
    verdacht, wand_z = False, (math.inf, -math.inf)
    for i in range(1, faces.Extent() + 1):
        f = faces.FindKey(i)
        pts = punkte(f)
        if auf(pts, s_aussen):
            art[i] = "A"
        elif auf(pts, s_innen):
            art[i] = "I"
        else:
            art[i] = "S"
            # Anbauteil-Verdacht: Merkmalsfläche ragt über die Außenkontur hinaus (Bearbeitungen liegen immer innerhalb;
            # y minimal versetzt, damit der Strahl der Innenprüfung nicht genau durch Teilungspunkte der Kontur läuft).
            # Erhabene Schrift bis GRAVUR_DICKE ist kein Anbauteil (Patrick 29.10.2026: sonst lange Trennversuche)
            verdacht = verdacht or any(_abstand_zug(p.X(), p.Y(), s_aussen) > GRAVUR_DICKE and
                                       not _im_material(p.X(), p.Y() + 1.37e-6, s_aussen) for p in pts)
        if art[i] != "S":
            b_ = Bnd_Box()
            BRepBndLib.AddOptimal_s(f, b_, False, False)
            wand_z = (min(wand_z[0], b_.CornerMin().Z()), max(wand_z[1], b_.CornerMax().Z()))
        flaeche_art[art[i]] += _flaeche(f)
    # … oder Material jenseits der Wandflächen (Kopfplatte) oder eine eingebuchtete Außenkontur (Schnitt durch ein
    # Anbauteil); dann versucht analysiere die Trennung (_getrennt_messen)
    t._anbau_verdacht = verdacht or wand_z[0] - zmin > 0.01 or zmax - wand_z[1] > 0.01 or \
        ws[0][0] < 0.98 * _huellflaeche(s_aussen)
    # Gegenprobe: Schnitt- und Merkmalsflächen sind bei einem Rohrteil viel kleiner als der Außenmantel. Sonst ist
    # die Lage falsch erkannt (z. B. der Mantel als Schnittkontur) – dann lieber keine Maße als falsche.
    if flaeche_art["S"] > flaeche_art["A"]:
        u = Teil(datei=datei, koerper=koerper)
        u.hinweise.append("Erkennung unsicher: Schnittflächen größer als der Außenmantel, keine Maße übernommen. "
                          "Teil bitte prüfen.")
        return u

    kf = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(lok, TopAbs_EDGE, TopAbs_FACE, kf)
    vmap = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(lok, TopAbs_VERTEX, vmap)

    # Merkmale = zusammenhängende Schnittflächen (über gemeinsame Kanten)
    eltern = {}

    def finde(x):
        while eltern.setdefault(x, x) != x:
            eltern[x] = eltern[eltern[x]]
            x = eltern[x]
        return x

    kanten_info = []   # (Kante, Menge Flächenindizes)
    for i in range(1, kf.Extent() + 1):
        fi = {faces.FindIndex(f) for f in kf.FindFromIndex(i)}
        kanten_info.append((kf.FindKey(i), fi))
        s_faces = [f for f in fi if art[f] == "S"]
        for f in s_faces:
            finde(f)
            if f != s_faces[0]:
                eltern[finde(f)] = finde(s_faces[0])

    merkmale = {}  # Wurzel -> dict(faces, aussenkanten, durch)
    for f, a_ in art.items():
        if a_ == "S":
            merkmale.setdefault(finde(f), dict(faces=[], kanten=[], durch=False, innen_kanten=[]))["faces"].append(f)
    for e, fi in kanten_info:
        arten = {art[f] for f in fi}
        for f in fi:
            if art[f] == "S":
                m = merkmale[finde(f)]
                if "A" in arten:
                    m["kanten"].append(e)
                if "I" in arten:
                    m["durch"] = True
                    if e not in m["innen_kanten"]:
                        m["innen_kanten"].append(e)

    def konturzuege(kanten):
        """Kanten zu geschlossenen Konturzügen gruppieren (über gemeinsame Eckpunkte)."""
        ve = {}

        def fv(x):
            while ve.setdefault(x, x) != x:
                ve[x] = ve[ve[x]]
                x = ve[x]
            return x
        for e in kanten:
            vs = [vmap.FindIndex(v) for v in _liste(e, TopAbs_VERTEX)]
            for v in vs:
                ve[fv(v)] = fv(vs[0])
        zuege = {}
        for e in kanten:
            zuege.setdefault(fv(vmap.FindIndex(_liste(e, TopAbs_VERTEX)[0])), []).append(e)
        return list(zuege.values())

    def konturen_zaehlen(kanten):
        return len(konturzuege(kanten))

    TOL_Z = 0.01
    bohrungen = {}
    ref = _bezug(ax3, t.profilform)
    abw = _Abwicklung(s_aussen, ref)
    if t.profilform in ("Quadratrohr", "Rechteckrohr"):
        try:
            _laengssicken_melden(t, s_aussen, s_innen, x0, y0, x1, y1, abw, passend,
                                lambda a_: (zmin + a_ * t.laenge, _schnitt(lok_q, zmin + a_ * t.laenge)))
        except Exception as e_:  # noqa: BLE001 – Meldung darf die Messung nie stören: Grund als Hinweis
            t.hinweise.append(f"Längssicke nicht prüfbar ({type(e_).__name__}): Querschnitt prüfen")
    kasten = t.profilform in ("Quadratrohr", "Rechteckrohr")
    hx, hy = bx / 2, by / 2
    enden = {"EA": [[], 0.0, []], "EB": [[], 0.0, []]}     # Flächen, Schnittlänge und Kanten je Ende
    fasen = {}              # Ende ('A'/'B') mit Fase -> Außenkontur gerade (senkrecht zur Achse)
    fasen_lage = {}         # Ende -> [(z der Außenkante, Spanne in z, Flächen)] je Fase
    liste = _KonturListe()

    def umriss_innen(innen_kanten, d):
        """Abgewickelter Rand einer Kontur auf der Innenwand [[u, z]] (u über den Winkel wie 'umriss'): der Zug der
        Innenkanten, dessen Mitte der Mitte der Kontur außen am nächsten liegt; None ohne Innenkanten."""
        best = None
        for zi in konturzuege(list(innen_kanten)):
            um = _umriss_uv(zi, abw, zmin, d["u"])
            if not um or len(um) < 3:
                continue
            uc = (max(p[0] for p in um) + min(p[0] for p in um)) / 2
            zc = (max(p[1] for p in um) + min(p[1] for p in um)) / 2
            ab = math.hypot(uc - d["u"], zc - d["z"])
            if best is None or ab < best[0]:
                best = (ab, um)
        return best[1] if best else None

    def lage_auf_rohr(zug):
        """Abgewickelte Kontur -> Form, Maße, Mitte (z ab Ende A, Winkel, Seite), Normale der Wand dort."""
        uv = [(abw.u(p.X(), p.Y()), p.Z() - zmin) for p in _punkte_kanten(zug)]
        uv = _u_entrollen(uv, abw.umfang)      # über die 0°-Naht fortlaufend
        form, (uc, vc), lage = _form_2d(uv)
        winkel, px, py = abw.punkt(uc)
        seite = None
        if kasten:
            dx, dy = px - abw.cx, py - abw.cy
            if abs(abs(dx) - hx) < 0.05 or abs(abs(dy) - hy) < 0.05:
                seite = f"{round(winkel / 90) % 4 * 90}°"
            else:
                seite = "Ecke"
        (wa, ax_, ay_), (wb, bx_, by_) = abw.punkt(uc - 0.5), abw.punkt(uc + 0.5)
        tl = math.hypot(bx_ - ax_, by_ - ay_) or 1.0
        tx, ty = (bx_ - ax_) / tl, (by_ - ay_) / tl
        if (wb - wa + 180) % 360 - 180 < 0:         # Tangente in Richtung steigender Umfangswinkel (quer +)
            tx, ty = -tx, -ty
        nx, ny = ty, -tx
        if nx * (px - abw.cx) + ny * (py - abw.cy) < 0:     # Normale nach außen
            nx, ny = -nx, -ny
        rr = math.hypot(px - abw.cx, py - abw.cy)
        if t.profilform == "Rundrohr" and rr > 0 and _abwicklungskern_an():
            # Rundrohr exakt: Normale = Richtung von der Mitte (die Sehne des Umrisses über ±0,5 mm kippt je nach Lage
            # der Stützpunkte bis zu einer halben Teilung, bei Ø40 0,72° – eine radiale Bohrung galt dann als schräg)
            ex, ey = (px - abw.cx) / rr, (py - abw.cy) / rr
            qx, qy = (-ey, ex) if -ey * tx + ex * ty >= 0 else (ey, -ex)
            nx, ny, tx, ty = ex, ey, qx, qy
        normale = (nx, ny, tx, ty)
        u = uc % abw.umfang
        d = dict(z=round(vc, 2), winkel=round(winkel % 360, 1) % 360,
                 u=round(0.0 if abw.umfang - u < 0.005 else u, 2), seite=seite)
        um = _umriss_uv(zug, abw, zmin, d["u"])
        if um:
            d["umriss"] = um
            if kasten:
                d["waende"] = waende(um)
        return form, lage, d, normale

    def waende(um):
        """Wände (Seiten wie 'seite', z. B. '0°', '90°'), die eine abgewickelte Kontur berührt; Ecken zählen nicht."""
        out, us = [], []
        for (u0, _), (u1, _) in zip(um, um[1:] + um[:1]):     # auch zwischen den Eckpunkten des Umrisses
            n = max(1, int(abs(u1 - u0)))
            us += [u0 + (u1 - u0) * i / n for i in range(n)]
        for u in us:
            _, x, y = abw.punkt(u)
            dx, dy = x - abw.cx, y - abw.cy
            if abs(abs(dy) - hy) < 0.05:
                mx, my = abw.cx, abw.cy + math.copysign(hy, dy)
            elif abs(abs(dx) - hx) < 0.05:
                mx, my = abw.cx + math.copysign(hx, dx), abw.cy
            else:
                continue
            s = f"{round(abw.theta(mx, my) / 90) % 4 * 90}°"
            if s not in out:
                out.append(s)
        return out

    def tiefe(fl):
        """Größte Tiefe eines nicht durchgehenden Merkmals unter der Außenhaut [mm] (Abstand seiner Eckpunkte von
        der Außenkontur im Querschnitt)."""
        return max((_abstand_zug(p.X(), p.Y(), s_aussen) for f in fl
                    for p in _punkte_kanten(_liste(faces.FindKey(f), TopAbs_EDGE), 1.0)), default=0.0)

    def zylinder_einheitlich(fl, mit_boden=False):
        """(gp_Cylinder, Ø), wenn alle Flächen Zylinder gleichen Radius quer zum Rohr sind (bei mit_boden dürfen
        ebene oder kegelige Bohrungsgründe dazukommen), sonst None."""
        zyl, radien, alle = None, set(), []
        for f in fl:
            z_ = _zylinder(faces.FindKey(f))
            if z_ is None:
                if mit_boden and _ebene(faces.FindKey(f)) is not None or mit_boden and \
                        BRepAdaptor_Surface(TopoDS.Face(faces.FindKey(f))).GetType() == GeomAbs_Cone:
                    continue
                return None
            if abs(z_.Axis().Direction().Z()) > 0.99:
                return None
            zyl = z_
            alle.append(z_)
            radien.add(round(z_.Radius(), 2))
        return (zyl, round(2 * radien.pop(), 2)) if zyl is not None and len(radien) == 1 and gleiche_achse(alle) \
            else None

    def rund_2d(dm, sonst):
        """Bohrung im Rundrohr beim 2D-Schnitt (Strahl zur Rohrmitte): Schnittlänge auf der Außenhaut, innen Ø dm
        (dreid.bohrung_2d_rundrohr, STEP-JSON 1.11); andere Profile oder unpassende Maße: sonst."""
        if t.profilform != "Rundrohr":
            return sonst
        return dreid.bohrung_2d_rundrohr(dm, t.abm_a, t.wandstaerke) or sonst

    def schraeg(zyl, normale):
        dz = zyl.Axis().Direction()
        c = abs(dz.X() * normale[0] + dz.Y() * normale[1])
        return round(math.degrees(math.acos(min(1.0, c))), 2)

    def neigung(zyl, normale):
        """Neigung der Bohrungsachse gegen die Wandnormale (3D-Schnittbearbeitung, Schema 1.5): längs (+ Richtung
        Ende B) und quer (+ Richtung steigender Umfangswinkel, von Ende A gesehen im Uhrzeigersinn) in Grad, als
        Winkel der Projektion (tan² gesamt = tan² längs + tan² quer)."""
        dz = zyl.Axis().Direction()
        n = dz.X() * normale[0] + dz.Y() * normale[1]
        q = dz.X() * normale[2] + dz.Y() * normale[3]
        z = dz.Z()
        if n < 0:                                   # Achse nach außen
            n, q, z = -n, -q, -z
        if n < 1e-9:
            return None, None
        return round(math.degrees(math.atan2(z, n)), 2) + 0.0, round(math.degrees(math.atan2(q, n)), 2) + 0.0

    def bohrung_sonder(ba, kanten, flaechen=()):
        """Senkung: der Laser schneidet die Bohrung (π × Ø), Senken ist Nacharbeit; Fließloch: der Laser schneidet
        nichts (Loch formt das Fließbohrwerkzeug), im Programm wählbar als kleines Loch oder Gravur."""
        art_, dm, aussen = ba
        form, lage, d, normale = lage_auf_rohr(kanten)
        d.update(durchgehend=True, art=art_, durchmesser=dm)
        if art_ == "Gewinde":
            # ausmodelliertes Gewinde: der Laser schneidet das Kernloch (Ø innen), Gewinde ist Nacharbeit (€/Stück)
            schnitt = rund_2d(dm, math.pi * dm)
            t.innen += schnitt
            t.innen_konturen += 1
            t.konturen += 1
            t.innen_liste.append((dm, schnitt))
            bohrungen[dm] = bohrungen.get(dm, 0) + 1
            d.update(art="Bohrung", gewinde=gewinde_aus_nenn(aussen, dm), gewinde_aussen=aussen,
                     schnittlaenge=round(schnitt, 2), huellmass=dm, schraeg=0.0,
                     hinweis="Gewinde im Modell: Laser schneidet das Kernloch")
        elif art_ == "Senkung":
            schnitt = rund_2d(dm, math.pi * dm)
            t.innen += schnitt
            t.innen_konturen += 1
            t.konturen += 1
            t.innen_liste.append((dm, schnitt))
            t.senkungen[(dm, aussen)] = t.senkungen.get((dm, aussen), 0) + 1
            d.update(senk_durchmesser=aussen, schnittlaenge=round(schnitt, 2), huellmass=dm,
                     hinweis="Laser schneidet die Bohrung, Senkung ist Nacharbeit")
            if kegel_durch_wand(flaechen):
                d.update(schweissfase=True, hinweis=SCHWEISSFASE_HINWEIS)
        else:
            t.fliessloecher[dm] = t.fliessloecher.get(dm, 0) + 1
            d.update(kragen_durchmesser=aussen, schnittlaenge=0.0,
                     hinweis="Fließlochbohrung (Flowdrill): nicht im Schneidweg")
        liste.append(d)

    _merkmale_je_ende_trennen(merkmale, konturzuege, faces, zmin, zmax, TOL_Z)
    _beruehrende_bohrungen_trennen(merkmale, faces)
    for m in merkmale.values():
        kanten = m["kanten"]
        liste.aktuell = kanten
        if not kanten:
            liste.append(dict(art="Innenmerkmal", durchgehend=False, z=None, winkel=None, u=None, seite=None,
                              schnittlaenge=0.0, hinweis="nur auf der Innenseite, von außen nicht sichtbar"))
            t.hinweise.append("Merkmal nur auf der Innenseite gefunden, nicht gerechnet")
            continue
        laenge = sum(_kantenlaenge(e) for e in kanten)
        n = konturen_zaehlen(kanten)
        if not m["durch"]:
            m["art"] = "G"
            t.gravur += laenge
            t.gravur_konturen += n
            sack = zylinder_einheitlich(m["faces"], mit_boden=True)
            tief = round(tiefe(m["faces"]), 2)
            if sack and tief <= GRAVUR_TIEFE:      # flache runde Prägung: Gravur, keine Sackbohrung
                sack = None
            for zug in konturzuege(kanten):
                liste.aktuell = zug
                form, lage, d, normale = lage_auf_rohr(zug)
                if sack:
                    d.update(art="Sackbohrung", durchgehend=False, durchmesser=sack[1], schraeg=schraeg(sack[0], normale),
                             tiefe=tief, hinweis="nicht durchgehend, mit dem Laser nicht herstellbar")
                else:
                    d.update(art="Gravur", durchgehend=False, laenge=round(form[1], 2), breite=round(form[2], 2),
                             tiefe=tief, hinweis="nicht durchgehend (Markierung/Vertiefung), nicht im Schneidweg")
                    if form[0] == "Kreis":
                        d.update(breite=round(form[1], 2), durchmesser=round(form[1], 2))
                d["schnittlaenge"] = round(sum(_kantenlaenge(e) for e in zug), 2)
                liste.append(d)
            if sack:
                t.hinweise.append(f"Sackbohrung Ø{sack[1]:g} gefunden (nicht laserbar), prüfen")
            continue
        bb = Bnd_Box()
        for e in kanten:
            BRepBndLib.AddOptimal_s(e, bb, False, False)
        gz0, gz1 = bb.CornerMin().Z(), bb.CornerMax().Z()
        m["art"] = "EA" if gz0 - zmin < TOL_Z else "EB" if zmax - gz1 < TOL_Z else "K"
        fase = _fase_ende([faces.FindKey(f) for f in m["faces"]], zmin, zmax, gz0, gz1) if m["art"] == "K" else None
        if fase:
            # Fase am Ende (Patrick 22.10.2026): wird nicht gelasert; der Laser schneidet an der längsten Stelle,
            # Schnittlänge = Außenkontur, an der die Fase beginnt, Länge = längste Länge des Teils
            m["art"] = "E" + fase
            fasen[fase] = gz1 - gz0 < TOL_Z
            fasen_lage.setdefault(fase, []).append(((gz0 + gz1) / 2, gz1 - gz0, [faces.FindKey(f) for f in m["faces"]]))
            if fase == "A":
                t.ende_a += laenge
                t.ende_a_gerade = fasen[fase] and t.ende_a == laenge
            else:
                t.ende_b += laenge
                t.ende_b_gerade = fasen[fase] and t.ende_b == laenge
        elif gz0 - zmin < TOL_Z:
            t.ende_a += laenge
            t.ende_a_gerade = (gz1 - zmin < TOL_Z) if t.ende_a == laenge else False
        elif zmax - gz1 < TOL_Z:
            t.ende_b += laenge
            t.ende_b_gerade = (zmax - gz0 < TOL_Z) if t.ende_b == laenge else False
        else:
            ba = bohrung_art([faces.FindKey(f) for f in m["faces"]], kanten)
            if ba:
                bohrung_sonder(ba, kanten, [faces.FindKey(f) for f in m["faces"]])
                continue
            t.innen += laenge
            t.innen_konturen += n
            # Rundbohrung: nur Zylinderflächen gleichen Radius, Achse quer zum Rohr
            rund = zylinder_einheitlich(m["faces"])
            if rund:
                d = rund[1]
                bohrungen[d] = bohrungen.get(d, 0) + n
            for zug in konturzuege(kanten):
                liste.aktuell = zug
                form, lage, d, normale = lage_auf_rohr(zug)
                # Hüllmaß für die Konturklasse: Bohrung = Ø, sonst größte Seite des kleinsten (gedrehten) Rechtecks
                # um die abgewickelte Kontur. So zählen schräge Langlöcher und Schlitze um ein Rundrohr mit ihrer
                # wahren Länge (der achsparallele Hüllquader wäre kleiner).
                groesse = rund[1] if rund else max(form[1:])
                schnitt = sum(_kantenlaenge(e) for e in zug)
                sr = schraeg(rund[0], normale) if rund else None
                if rund and sr < SCHRAEG_3D:          # 2D im Rundrohr: außen breiter als die Konstruktion
                    neu_ = rund_2d(rund[1], schnitt)
                    t.innen += neu_ - schnitt
                    schnitt = neu_
                t.innen_liste.append((groesse, schnitt))
                d.update(durchgehend=True, schnittlaenge=round(schnitt, 2), huellmass=round(groesse, 2))
                # Zylinderwand, aber kein Loch (G4, RP04): Achse fast in der Wandebene oder Rand viel länger als der
                # (schräg geschnittene) Kreis
                kein_kreis = bool(rund) and (sr >= BOHRUNG_SCHRAEG_MAX or schnitt > BOHRUNG_UMFANG_MAX * math.pi
                                             * rund[1] / math.cos(math.radians(sr)))
                if kein_kreis:
                    # nicht als Bohrung zählen (sonst Bohr-/Gewindevorschläge aus der Summe je Ø)
                    bohrungen[rund[1]] -= 1
                    if bohrungen[rund[1]] <= 0:
                        del bohrungen[rund[1]]
                    d["hinweis"] = (f"Zylinderfläche Ø{rund[1]:g}, Schnitt {schnitt:.1f} mm statt π·Ø: "
                                    f"keine Bohrung, Kontur wie in der STEP").replace(".", ",")
                if len(d.get("waende") or ()) > 1 or form[0] == "Ausschnitt" and not rund or kein_kreis:
                    # über mehrere Wände oder keine Grundform (Patrick 23.10.2026): Sonderkontur mit Umriss
                    d.update(art="Sonderkontur", laenge=round(form[1], 2), breite=round(form[2], 2))
                elif rund:
                    d.update(art="Bohrung", durchmesser=rund[1], schraeg=sr)
                    if d["schraeg"] >= SCHRAEG_3D:
                        d["neigung_l"], d["neigung_q"] = neigung(rund[0], normale)
                    ax = rund[0].Axis()
                    d["_achse"] = (ax.Location(), ax.Direction())
                    st = _stutzen(ax, d, abw, ref, zmin) if t.profilform in ("Rundrohr", "Quadratrohr", "Rechteckrohr") \
                        else None
                    if st:
                        d["stutzen"] = st
                elif form[0] == "Kreis":
                    d.update(art="Bohrung", durchmesser=round(form[1], 2))
                elif form[0] == "Langloch":
                    d.update(art="Langloch", laenge=round(form[1], 2), breite=round(form[2], 2),
                             richtung=round(lage, 1))
                elif form[0] == "Rechteck":
                    d.update(art="Rechteckausschnitt", laenge=round(form[1], 2), breite=round(form[2], 2),
                             richtung=round(lage, 1))
                if not rund or d["art"] == "Sonderkontur":  # Bohrungen: Neigung der Achse (oben); sonst Flächen
                    d["schwenk"] = schwenk([faces.FindKey(f) for f in m["faces"]], zug, abw)
                    if (d["schwenk"] or 0) >= SCHRAEG_3D and d.get("umriss"):
                        # schräge Schnittfläche (Patrick 25.11.2026, „im Editor wie in der STEP“): Rand auf der
                        # Innenwand, Umfangsposition über den Winkel um die Achse wie der Umriss außen
                        ui = umriss_innen(m.get("innen_kanten") or (), d)
                        if ui:
                            d["umriss_innen"] = ui
                liste.append(d)
        if m["art"] in enden:
            enden[m["art"]][0] += [faces.FindKey(f) for f in m["faces"]]
            enden[m["art"]][1] += laenge
            enden[m["art"]][2] += kanten
        t.konturen += n
    # gegenüberliegende Bohrungen (gleiche Achse, gleicher Ø): eine Bohrung durch beide Wände
    bo = [d for d in liste if d.get("_achse")]
    for i, a_ in enumerate(bo):
        for b_ in bo[i + 1:]:
            (pa, da), (pb, db) = a_["_achse"], b_["_achse"]
            if a_["durchmesser"] == b_["durchmesser"] and abs(abs(da.Dot(db)) - 1) < 1e-6 and \
                    gp_Vec(pa, pb).Crossed(_vec(da)).Magnitude() < 0.01:
                a_["gegenueber"], b_["gegenueber"] = True, True
    for d in liste:
        d.pop("_achse", None)
    try:
        t.bilanz = _schneidweg_bilanz(kanten_info, art, liste, enden)
    except Exception as e_:     # noqa: BLE001 – Prüfung darf die Messung nie stören
        t.bilanz = dict(ok=None, fehler=f"{type(e_).__name__}: {e_}")
    _bilanz_melden(t)
    kopf = []
    try:
        topologie = ende_a_wertung(lok, zmin, zmax)
    except Exception:  # noqa: BLE001 – Prüfung darf die Messung nie stören
        topologie = None
    schnitt_ende = [None]      # Strahlschnitt des Körpers für ende_schnittflaeche, für beide Enden einmal geladen
    for art_, name, z in (("EA", "Ende A", 0.0), ("EB", "Ende B", t.laenge)):
        fl, lg, kt = enden[art_]
        rund = t.profilform == "Rundrohr"
        e = _endform(fl, lg, ref, art_[1], rund, (t.abm_a or 0) / 2 if rund else None) if fl else dict(form="nicht erkannt", gehrung=None, um_x=None,
                                                          um_y=None, richtung=None, schnittlaenge=0.0)
        if art_[1] in fasen:
            gerade = fasen[art_[1]] and abs(lg - enden[art_][1]) < 1e-9
            e.update(form="gerade" if gerade else "komplex", gehrung=0.0 if gerade else None,
                     um_x=0.0 if gerade else None, um_y=0.0 if gerade else None, richtung=None, fase=True,
                     hinweis="Fase: nicht gelasert, Schnitt an der längsten Stelle")
            t.hinweise.append(f"{name}: {FASE_HINWEIS}, wird nicht gelasert; Länge und Schneidweg an der längsten "
                              "Stelle angenommen")
            e.update(_fase_mass(fasen_lage.get(art_[1]) or (), art_[1], zmin, zmax, t.wandstaerke, s_aussen))


        if e.get("aufgebohrt"):
            t.hinweise.append(f"{name}: {AUFGEBOHRT_HINWEIS}")
        if e["form"] == "komplex" and kt:
            e.update(_ende_flaechen(fl, kt, abw.cx, abw.cy, ref, zmin + z) or {})
            gg = _gegenrohr(fl, abw.cx, abw.cy, ref, art_[1], t.abm_a / 2 if t.profilform == "Rundrohr" else 0.0)
            if gg:
                e["gegenrohr"] = gg
            else:
                zwei = _gegenrohre(fl, abw.cx, abw.cy, ref, art_[1], t.abm_a / 2 if t.profilform == "Rundrohr" else 0.0)
                if zwei:
                    e["gegenrohre"] = zwei
                    e["endart"] = ENDART_KNOTEN       # nur Anzeige/Text (Patrick 16.12.2026, F5), Preis unverändert
                    t.hinweise.append(f"{name}: {ZWEI_ROHRE_HINWEIS} (Ø " + " und Ø ".join(
                        f"{g['d']:g}".replace(".", ",") for g in zwei) + ")")
            um = _umriss_uv(kt, abw, zmin)      # z. B. Ausklinkung am Ende: echter Umriss für die Darstellung
            if um:
                e["umriss"] = um
        if fl and kt and art_[1] not in fasen:
            e["schwenk"] = schwenk(fl, kt, abw)
        e["huellmass"] = _ende_huellmass(_punkte_kanten(kt)) if kt else None
        setattr(t, "ende_a_huelle" if art_ == "EA" else "ende_b_huelle", e["huellmass"] or 0.0)
        flaeche = None
        if e["form"] == "komplex" and kt and not e.get("fase") and not e.get("aufgebohrt"):
            try:
                if schnitt_ende[0] is None:
                    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
                    schnitt_ende[0] = IntCurvesFace_ShapeIntersector()
                    schnitt_ende[0].Load(lok, 1e-4)
                flaeche = ende_schnittflaeche(lok, kt, abw, zmin, zmax, art_[1], schnitt_ende[0])
            except Exception as fehler_:  # noqa: BLE001 – Prüfung darf die Messung nie stören: Grund steht im Ergebnis
                flaeche = dict(ok=False, fehler=f"{type(fehler_).__name__}: {fehler_}")
        try:
            e["pruefung"] = ende_pruefen(e, kt, topologie[0 if art_ == "EA" else 1][0] if topologie else None,
                                         flaeche)
        except Exception as fehler_:  # noqa: BLE001 – Prüfung darf die Messung nie stören
            e["pruefung"] = dict(vertrauen=None, gruende=[f"Prüfung fehlgeschlagen: {type(fehler_).__name__}"])
        kopf.append(dict(art=name, durchgehend=True, z=round(z, 2), winkel=None, u=None, seite=None, **e))
    _dicken_setzen(t, kopf, liste, s_aussen, s_aussen + s_innen,
                   lambda d: abw.punkt(d["u"])[1:] if d.get("u") is not None else None)
    t.konturen_liste = kopf + sorted(liste, key=lambda d: (d["z"] is None, d["z"] or 0, d["winkel"] or 0))
    _enden_sicherheit(t, kopf)
    # für die Anbauteile (_anbau_beschreiben): Abwicklung und Außenkontur im System ab Ende A (XY wie lok, z − zmin)
    tr = gp_Trsf()
    tr.SetTranslation(gp_Vec(0, 0, -z0))
    t._rahmen = dict(abw=abw, s_aussen=s_aussen, kasten=kasten, hx=hx, hy=hy, solid=solid,
                     aussen=TopoDS.Wire(BRepBuilderAPI_Transform(aussen, tr, True).Shape()))
    t.sicherheit["konturen"] = "wahrscheinlich" if any(
        d["art"] in ("Ausschnitt", "Innenmerkmal") or d.get("form") in ("komplex", "nicht erkannt") or
        d.get("seite") == "Ecke" for d in t.konturen_liste) else "sicher"
    t.bohrungen = dict(sorted(bohrungen.items()))
    if t.kammern > 1 and t.kontur_umfang:
        # Mehrkammerprofil: die Enden schneiden auch die Zwischenwände. Jede Zwischenwand verlängert die Innenkonturen
        # um zweimal ihre Länge; ohne sie wäre die Innenkontur etwa Außenkontur − 8 × Wand (Näherung).
        zwischen = max((innen_umfang - (t.kontur_umfang - 8 * t.wandstaerke)) / 2, 0.0)
        for ende in ("ende_a", "ende_b"):
            if getattr(t, ende):
                setattr(t, ende, getattr(t, ende) + zwischen * getattr(t, ende) / t.kontur_umfang)
        t.hinweise.append(f"Mehrkammerprofil: Zwischenwände {zwischen:.0f} mm je Ende im Schnitt (Näherung)")
    t.schneidweg = t.ende_a + t.ende_b + t.innen
    kennung = linien_kennung(t.konturen_liste, liste, enden)
    kanten_katalog(t, kanten_info, faces, art, kennung, zmin, netz)
    if netz:
        art_flaeche = dict(art)
        for m in merkmale.values():
            for f in m["faces"]:
                art_flaeche[f] = m.get("art", "K")
        t.netz = dreiecksnetz(lok, faces, art_flaeche, [(m.get("art", "K"), m["kanten"]) for m in merkmale.values()],
                              zmin, max(t.abm_a, t.abm_b), kennung=kennung)
        t._lk_liste = list(t.konturen_liste)     # Bezug der Nummern in netz['lk'] (step_messen.kontur_kennung)
        if t._kanten_detail is not None:
            t.netz["ka"] = t._kanten_detail
    t.bezug = ref
    return t


def nach_bezug_drehen(t):
    """Netz und Einbaulage (x_global) um die Rohrachse so drehen, dass +Y des Netzes die 0°-Richtung des
    Umfangswinkels ist (wie das Modell des Programms aus den Eingaben: Winkel w bei (−r sin w, r cos w)). Ohne das
    lagen Netz und Modell bei Rundrohren um die Bezugsrichtung (oberste Stelle in der Datei) und bei Kastenprofilen
    mit der Breitseite nach unten um 180° gegeneinander verdreht; die Lage in der Datei bleibt gleich. Erst ganz am
    Ende (step_messen), wenn Anbauteile, Gravur und Nähte im Messsystem fertig sind; danach bezug = 0."""
    w = math.radians(t.bezug or 0.0)
    t.bezug = 0.0
    if abs(math.sin(w)) < 1e-9 and math.cos(w) > 0:
        return
    c, s = math.cos(w), math.sin(w)
    if t.x_global and t.achse_global:
        x, z = gp_Vec(*t.x_global), gp_Vec(*t.achse_global)
        y = z.Crossed(x)
        n = x.Multiplied(c).Added(y.Multiplied(s))
        t.x_global = (n.X(), n.Y(), n.Z())

    def drehen(liste, schritt=3, stellen=2):
        for i in range(0, len(liste) - 1, schritt):
            x, y = liste[i], liste[i + 1]
            liste[i], liste[i + 1] = round(x * c + y * s, stellen), round(-x * s + y * c, stellen)
    for a in t.anbauteile or ():            # Gravur der Anbauteile (anbau.gravur_zuege) im selben System wie das Netz
        m = a.get("marke")
        if m:
            drehen(m["m"], 3, 3)
            drehen(m["c"], 2, 3)
            drehen(m["t"], 2, 6)
            drehen(m["n"], 2, 6)
        for zug in a.get("umriss_linien") or ():
            drehen(zug)
    if not t.netz:
        return
    drehen(t.netz.get("p") or [])
    for zuege in (t.netz.get("l") or {}).values():
        for zug in zuege:
            drehen(zug)
    for zuege in (t.netz.get("lg") or {}).values():     # genaue Anzeige-Linien (Geometrie-Katalog G1), 0,001 mm
        for zug in zuege.values():
            drehen(zug, 3, 3)
    for k in t.netz.get("ka") or ():        # Ebene „Alle Kanten“ (step_kantenkatalog)
        drehen(k.get("z") or [])


# ------------------------------------------------------------------ Bleche
# Ein Körper ist ein (ebenes) Blech, wenn er zwei parallele Hauptflächen hat, das Volumen der Hauptfläche mal ihrem
# Abstand entspricht (also überall gleich dick, keine Absätze oder Taschen) und die Dicke klein gegenüber der Breite
# ist. Die Dicke ist der Abstand der Hauptebenen, nicht die kleinste Kante des Hüllquaders: so stimmt sie auch bei
# gedrehten oder schräg liegenden Teilen. Länge und Breite kommen aus dem kleinsten umschreibenden Rechteck der
# Außenkontur in der Hauptebene.
# Flachstahl ist ein flacher Körper, der wie ein Stab aussieht (Patrick 20.10.2026, Frage 1 a): Breite bis
# FLACHSTAHL_BIS (Einstellung im Programm), Länge mindestens FLACHSTAHL_LAENGE × Breite und beide Längsseiten
# gerade über den größten Teil der Länge (Enden dürfen schräg oder ausgeklinkt sein). Alles andere Flache ist Blech.
FLACHSTAHL_BIS = 150.0          # mm
FLACHSTAHL_LAENGE = 3.0         # Länge mindestens 3 × Breite
BLECH_DICKE_ANTEIL = 0.2        # Dicke höchstens 1/5 der Breite
BLECH_DICKE_BLECHMODUS = 0.5    # mit „Flache Teile als: Blech“: Dicke höchstens halbe Breite (Patrick 03.11.2026)
# Patrick 03.11.2026 („Blech-Erkennung weiter verbessern“): ein Kantteil mit echten Biegeradien (außen = innen + Dicke,
# gleich dick) ist ein Blech gekantet, auch bei gleichbleibendem Querschnitt; das L-/U-/C-Profil bleibt als Auswahl.
# Ein Walzprofil (scharfe Außenecke) oder ein Normprofil bleibt Profil.
KANTRADIEN_BLECH = True
TOL_BLECH_VOLUMEN = 0.03        # Volumen = Hauptfläche × Dicke auf 3 %
FASE_FLAECHE_MIN = 0.75         # Blech mit Kantenfasen: kleinere Hauptfläche mindestens so viel der größeren
SCHARF_VOLUMEN_TOL = 0.2        # scharfkantig gezeichnetes Kantteil: Häute tragen das Volumen auf 20 % (0003: Wanne 16 %)
BLECH_ANBAU_MAX = 0.1           # Blech mit aufgesetzten Kleinteilen: diese höchstens 10 % des Volumens
TOL_EBENE = 0.01                # mm: Flächen in derselben Ebene
# Gleich dicke, gekantete Körper mit gleichbleibendem Querschnitt bleiben Profile (L, U, C, Kantprofil). Als
# gekantetes Blech gelten sie, wenn das Volumen deutlich unter Querschnitt × Länge liegt (Schenkel unterschiedlich
# lang oder ausgeschnitten, also kein Stangenmaterial).
GEKANTET_ANTEIL = 0.85


def _ebenen_gruppen(solid):
    """Ebene Flächen nach Normalenrichtung (ohne Vorzeichen) und Lage gruppiert:
    [(Richtung gp_Dir, [(Abstand, Fläche, [faces])])] – je Richtung die Ebenen, flächengrößte zuerst."""
    gruppen = []
    for f in _liste(solid, TopAbs_FACE):
        pl = _ebene(f)
        if pl is None:
            continue
        n, o = pl.Axis().Direction(), pl.Location()
        for g in gruppen:
            if abs(abs(g[0].Dot(n)) - 1) < 1e-5:
                break
        else:
            g = (n, [])
            gruppen.append(g)
        d = g[0]
        ab = o.X() * d.X() + o.Y() * d.Y() + o.Z() * d.Z()
        a = _flaeche(f)
        for e in g[1]:
            if abs(e[0] - ab) < TOL_EBENE:
                e[1] += a
                e[2].append(f)
                break
        else:
            g[1].append([ab, a, [f]])
    for g in gruppen:
        g[1].sort(key=lambda e: -e[1])
    return gruppen


GEWINDE_NENN = {3: 2.459, 4: 3.242, 5: 4.134, 6: 4.917, 8: 6.647, 10: 8.376, 12: 10.106, 14: 11.835, 16: 13.835,
                20: 17.294, 24: 20.752}     # ISO-Regelgewinde: Nenn-Ø -> Kern-Ø D1 des Muttergewindes (ISO 965)


def gewinde_aus_nenn(nenn, kern=None, tol=0.3):
    """Gewinde (z. B. 'M8') zu einem modellierten Gewinde: Außen-Ø nenn (± tol) und, wenn bekannt, Kern-Ø kern höchstens
    so groß wie das Kernloch; sonst None."""
    for m, d1 in GEWINDE_NENN.items():
        if abs(nenn - m) <= tol and (kern is None or d1 - 0.4 <= kern <= m - 0.3):
            return f"M{m}"
    return None


SCHWEISSFASE_HINWEIS = ("Kegel durch die ganze Wand (Schweißfase): Laser schneidet die Bohrung innen, die Fase ist "
                        "Nacharbeit")


def kegel_durch_wand(flaechen):
    """True, wenn eine Senkung durch die ganze Wand geht: nur Kegel, kein Bohrungszylinder (Schweißfase an einer
    Innenkontur, Geometrie-Katalog C11). Geschnitten wird wie bei jeder Senkung der Ø an der Innenseite (Patrick
    28.10.2026); das Merkmal wird nur benannt."""
    kegel = False
    for f in flaechen:
        if _zylinder(f) is not None:
            return False
        kegel = kegel or BRepAdaptor_Surface(TopoDS.Face(f)).GetType() == GeomAbs_Cone
    return kegel


def bohrung_art(flaechen, aussenkanten, rohr=True):
    """Senkung, Fließlochbohrung (Flowdrill) oder modelliertes Gewinde aus den Flächen eines durchgehenden Merkmals und
    seinen Kanten auf der Außenhaut. Ergebnis: ("Senkung", Bohrungs-Ø, Senk-Ø), ("Fließloch", Ø, Kragen-Ø),
    ("Gewinde", Kern-Ø, Außen-Ø) oder None.
    Senkung: Kegel (Kegelsenkung) bzw. zweiter, größerer Zylinder mit ebenem Absatz (Zylindersenkung), außen größer
    als die Bohrung. Geschnitten wird der kleinste Ø – auch wenn die Senkung durch die ganze Wand geht und gar keine
    Bohrung mehr übrig ist (Kegel bis zur Innenseite: Ø dort, Patrick 28.10.2026). Fließloch: Kernloch (kleinster
    Zylinder) ist außen genau so groß, dazu ein koaxialer Kragen innen. Gewinde (im CAD ausmodelliert): Rillen als
    mehrere Kegel oder Schraubenflächen (Freiform) um eine Achse; Kern- und Außen-Ø aus dem Abstand der Kanten.
    rohr: Messsystem eines Rohrs (Z = Rohrachse, eine Bohrung steht quer dazu); False bei Blechen (Dateilage)."""
    zyl, kegel, sonst, ebenen, frei = [], [], 0, [], []
    for f in flaechen:
        z_ = _zylinder(f)
        if z_ is not None:
            if rohr and abs(z_.Axis().Direction().Z()) > 0.99:
                return None
            zyl.append(z_)
            continue
        s = BRepAdaptor_Surface(TopoDS.Face(f))
        typ = s.GetType()
        if typ == GeomAbs_Cone:
            kegel.append(s.Cone())
        elif typ == GeomAbs_Torus:
            sonst += 1
        elif typ == GeomAbs_Plane:
            ebenen.append(s.Plane().Axis().Direction())
        elif typ in (GeomAbs_BSplineSurface, GeomAbs_BezierSurface, GeomAbs_SurfaceOfRevolution):
            frei.append(f)
        else:
            return None
    if not (zyl or kegel) or not aussenkanten:
        return None
    ax = min(zyl, key=lambda c: c.Radius()).Axis() if zyl else kegel[0].Axis()
    richt = ax.Direction()
    if rohr and abs(richt.Z()) > 0.99:
        return None
    # Ringfläche des Kragens bzw. Absatz der Zylindersenkung: eben, quer zur Bohrungsachse. Andere Ebenen (Schlitz
    # oder Ausschnitt, der an einen Sattel anschließt, Patrick 27.10.2026) machen aus dem Merkmal keine Bohrung
    if any(abs(abs(n.Dot(richt)) - 1) > 1e-3 for n in ebenen):
        return None
    sonst += len(ebenen)

    def koaxial(a):
        return abs(abs(a.Direction().Dot(richt)) - 1) <= 1e-6 and \
            gp_Vec(ax.Location(), a.Location()).Crossed(_vec(richt)).Magnitude() <= 0.01
    if not all(koaxial(c.Axis()) for c in zyl) or not all(koaxial(k.Axis()) for k in kegel):
        return None

    def radial(punkte):
        return [gp_Vec(ax.Location(), p).Crossed(_vec(richt)).Magnitude() for p in punkte]
    abst = radial(_punkte_kanten(aussenkanten))
    alle = radial(_punkte_kanten([e for f in flaechen for e in _liste(f, TopAbs_EDGE)], 0.25))
    r_min, r_max = min(alle), max(alle)
    if frei:
        # Schraubenflächen eines Gewindes: rundum um die Achse, nur im Ring zwischen Kern und Außen-Ø
        pf = _punkte_kanten([e for f in frei for e in _liste(f, TopAbs_EDGE)], 0.25)
        ref = _vec(gp_Dir(1, 0, 0) if abs(richt.X()) < 0.9 else gp_Dir(0, 1, 0)).Crossed(_vec(richt))
        ref2 = _vec(richt).Crossed(ref)
        winkel = {int(math.degrees(math.atan2(gp_Vec(ax.Location(), p).Dot(ref2),
                                              gp_Vec(ax.Location(), p).Dot(ref))) // 30) for p in pf}
        if len(winkel) < 12 or r_max - r_min > 0.25 * r_max + 0.5:
            return None
        g = gewinde_aus_nenn(2 * r_max, 2 * r_min)
        return ("Gewinde", round(2 * r_min, 2), round(2 * r_max, 2)) if g else None
    if len(kegel) >= 3 and not frei:
        # Gewinde als Rillen (Kegel im Wechsel), z. B. vereinfachter Export
        if r_max - r_min <= 0.25 * r_max + 0.5 and gewinde_aus_nenn(2 * r_max, 2 * r_min):
            return ("Gewinde", round(2 * r_min, 2), round(2 * r_max, 2))
        return None
    radien = sorted({round(c.Radius(), 2) for c in zyl})
    if kegel and len(kegel) <= 2 and len(radien) <= 1 and max(abst) > r_min + 0.1:
        # Kegelsenkung (auch durch die ganze Wand: dann ohne Zylinder, kleinster Ø an der Innenseite)
        if radien and abs(radien[0] - r_min) > 0.02:
            return None
        return ("Senkung", round(2 * r_min, 2), round(2 * max(abst), 1))
    if not kegel and len(radien) == 2 and sonst and min(abst) > radien[0] + 0.1 and \
            abs(max(abst) - radien[1]) < 0.05 and abs(min(abst) - radien[1]) < 0.05:
        # Zylindersenkung: außen nur der große Ø, innen die Bohrung
        return ("Senkung", round(2 * radien[0], 2), round(2 * radien[1], 1))
    if zyl and abs(min(abst) - min(radien)) < 0.05 and (len(radien) > 1 or sonst) and r_min > min(radien) - 0.05:
        # Kragen/Ringfläche liegen ganz um das Kernloch herum (nichts näher an der Achse als das Kernloch); eine
        # Bohrung bis an den Eckradius oder mit Steg 0,5 mm zur Nachbarbohrung hat Restflächen quer zur Achse näher
        # an der Achse – das ist eine gelaserte Bohrung, kein Fließloch (Patrick 03.11.2026, war Schnittlänge 0)
        return ("Fließloch", round(2 * min(radien), 2), round(2 * max(radien), 2))
    return None


def _zylinder_paare(solid, dicke, tol=0.02):
    """Fläche der Zylinderflächen, die paarweise koaxial im Abstand 'dicke' liegen (Biegezonen gekanteter Bleche)."""
    zyl = []
    for f in _liste(solid, TopAbs_FACE):
        sf = BRepAdaptor_Surface(TopoDS.Face(f))
        if sf.GetType() == GeomAbs_Cylinder:
            c = sf.Cylinder()
            zyl.append((c.Axis(), c.Radius(), _flaeche(f)))
    summe, benutzt = 0.0, set()
    for i, (ax1, r1, a1) in enumerate(zyl):
        for j in range(i + 1, len(zyl)):
            ax2, r2, a2 = zyl[j]
            if i in benutzt or j in benutzt or abs(abs(r1 - r2) - dicke) > tol:
                continue
            if abs(abs(ax1.Direction().Dot(ax2.Direction())) - 1) < 1e-5 and \
                    gp_Vec(ax1.Location(), ax2.Location()).Crossed(_vec(ax1.Direction())).Magnitude() < tol:
                summe += a1 + a2
                benutzt |= {i, j}
    return summe


def _senkboden(f):
    """Ebene Ringfläche eines Senkungsbodens: zwei oder mehr Drähte, alle Kreise (außen Senk-, innen Bohrungs-Ø)."""
    try:
        draehte = _liste(f, TopAbs_WIRE)
        return len(draehte) >= 2 and all(_wire_kreis(d) is not None for d in draehte)
    except Exception:  # unbekannte Kantenart: kein Senkungsboden
        return False


def _flach_pruefen(solid, volumen):
    """Blechmerkmale eines Körpers oder None. Ergebnis dict: art 'eben' (Hauptflächen tragen das ganze Volumen)
    oder 'gekantet' (gleich dicke Schenkel in mindestens zwei Richtungen, verbunden über Biegezonen), dicke,
    hauptflaeche (Face), richtung (Normale), mitte (Punkt der Hauptebene)."""
    gruppen = _ebenen_gruppen(solid)
    kandidaten = [(g, g[1][0], g[1][1]) for g in gruppen if len(g[1]) >= 2]
    if not kandidaten or volumen <= 0:
        return None
    g, e1, e2 = max(kandidaten, key=lambda k: k[1][1])
    # die zweite Hauptfläche: die größte parallele Ebene in einem anderen Abstand
    dicke = round(abs(e1[0] - e2[0]), 3)     # schräg im Raum: 3.9999999 -> 4.0 (Rundungsrest der Lage)
    if dicke < 0.05:
        return None
    haupt = max(e1[2], key=_flaeche)
    pl = _ebene(haupt)
    erg = dict(dicke=dicke, hauptflaeche=haupt, richtung=g[0], mitte=pl.Location(), flaeche_oben=e1[1],
               flaeche_unten=e2[1], teilflaechen=len(e1[2]))
    # eben: nur diese beiden Ebenen in der Richtung (keine Absätze, Taschen oder Gravuren), Volumen = Fläche × Dicke
    # Böden von Zylindersenkungen (Ringflächen nur mit Kreisen, Patrick 05.11.2026: Schweißtischplatte 12 mm mit
    # Senkungen wurde Frästeil) zählen nicht als Absatz: die Senkung ist eine Zusatzarbeit am Blech
    weitere = [e for e in g[1][2:] if e[1] > 1e-3 * e1[1] and not all(_senkboden(f) for f in e[2])]
    # (Senkungen nehmen auf einer Seite Fläche weg: Volumen liegt zwischen kleinerer und größerer Fläche × Dicke)
    if not weitere and e2[1] >= 0.9 * e1[1] and \
            min(e1[1], e2[1]) * dicke * (1 - TOL_BLECH_VOLUMEN) <= volumen <= \
            max(e1[1], e2[1]) * dicke * (1 + TOL_BLECH_VOLUMEN):
        return dict(erg, art="eben")
    # Blech mit kleinen aufgesetzten Teilen (Einpressmuttern/-bolzen, 0003-400-001 Platte 9,5 mm, A4 Prüfsammlung
    # 07.11.2026): weitere Ebenen nur außerhalb der Platte, die Platte trägt fast das ganze Volumen. Die Anbauten sind
    # Zukaufteile; das Blech wird ohne sie gemessen (ihre Sitze sind Löcher in der Platte).
    lo, hi = sorted((e1[0], e2[0]))
    if weitere and e2[1] >= 0.9 * e1[1] and all(e[0] < lo - TOL_EBENE or e[0] > hi + TOL_EBENE for e in weitere) \
            and (1 - BLECH_ANBAU_MAX) * volumen <= e1[1] * dicke <= volumen * (1 + TOL_BLECH_VOLUMEN):
        return dict(erg, art="eben", anbauten=round(1 - min(e1[1], e2[1]) * dicke / volumen, 3))
    # Brennteil mit Schweißfasen an den Kanten (Baggerschaufel 640 × 80, A4 Prüfsammlung 07.11.2026): eine Hauptfläche
    # ist um die Fasen kleiner, sonst nur schräge Ebenen; das Volumen liegt zwischen kleiner und großer Fläche × Dicke.
    # Die Außenkontur ist die größere Hauptfläche (wie in der STEP), die Fasen stehen als Hinweis am Blech.
    if not weitere and FASE_FLAECHE_MIN * e1[1] <= e2[1] < 0.9 * e1[1] and \
            e2[1] * dicke * (1 - TOL_BLECH_VOLUMEN) <= volumen <= e1[1] * dicke * (1 + TOL_BLECH_VOLUMEN):
        schraeg = [gr for gr in gruppen if 0.05 < abs(gr[0].Dot(g[0])) < 0.95]
        if schraeg and all(abs(gr[0].Dot(g[0])) < 1e-5 or 0.05 < abs(gr[0].Dot(g[0])) < 0.95 or gr is g
                           for gr in gruppen):
            return dict(erg, art="eben", fasen=len(schraeg))
    # gekantet: alle Ebenenpaare im Abstand 'dicke' (je Richtung) und koaxiale Biegezonen tragen das Volumen
    paare, richtungen = 0.0, 0
    for _, ebenen in gruppen:
        # größte Flächen zuerst, Partner die größte Ebene im Abstand 'dicke': kleine Stirnflächen eines Freischnitts
        # nehmen sonst einem Schenkel die Gegenseite weg (C mit flachen Enden, Patrick 05.11.2026)
        frei = sorted(ebenen, key=lambda e: (-e[1], e[0]))
        gefunden = False
        while frei:
            a = frei.pop(0)
            b = max((x for x in frei if abs(abs(x[0] - a[0]) - dicke) < 0.02), key=lambda x: x[1], default=None)
            if b is not None:
                frei.remove(b)
                paare += a[1] + b[1]
                gefunden = True
        richtungen += gefunden
    biegungen = _zylinder_paare(solid, dicke)
    paare += biegungen
    if richtungen < 2:
        return None
    if biegungen > 0 and abs(volumen - paare / 2 * dicke) <= TOL_BLECH_VOLUMEN * 1.5 * volumen:
        return dict(erg, art="gekantet", biegungen=biegungen)
    # scharfkantig gezeichnet (Patrick 23.10.2026, Frage 1 a): Kantteil, wenn sich zwei Blechhäute mit Schenkeln
    # finden (ein T-Stoß oder Walzprofil ungleicher Dicke nicht; step_abwicklung)
    if biegungen == 0 and abs(volumen - paare / 2 * dicke) <= SCHARF_VOLUMEN_TOL * volumen:
        from step_abwicklung import abwickeln
        try:
            abw = abwickeln(solid, dicke)
        except Exception:  # Abwicklung ist nur ein Versuch
            abw = None
        if abw and "fehler" not in abw and not abw.get("rohr"):
            return dict(erg, art="gekantet", abwicklung=abw)
    return None


def _wire_kreis(draht):
    """Durchmesser, wenn der Draht ein Kreis ist (Kreiskanten mit gleichem Mittelpunkt und Radius), sonst None."""
    from OCP.GeomAbs import GeomAbs_Circle
    kreise = []
    for e in _liste(draht, TopAbs_EDGE):
        c = BRepAdaptor_Curve(TopoDS.Edge(e))
        if c.GetType() != GeomAbs_Circle:
            return None
        kreise.append(c.Circle())
    if not kreise:
        return None
    r, m = kreise[0].Radius(), kreise[0].Location()
    if all(abs(k.Radius() - r) < 1e-3 and k.Location().Distance(m) < 1e-3 for k in kreise):
        return round(2 * r, 3)
    return None


def _draht_laenge(draht):
    return sum(_kantenlaenge(e) for e in _liste(draht, TopAbs_EDGE))


def _draht_punkte(draht, schritt=0.5):
    """Punkte eines Drahts der Reihe nach (Kanten verbunden, Richtung beachtet), ohne doppelte Endpunkte."""
    from OCP.BRepTools import BRepTools_WireExplorer
    from OCP.TopAbs import TopAbs_REVERSED
    out = []
    ex = BRepTools_WireExplorer(TopoDS.Wire(draht))
    while ex.More():
        e = ex.Current()
        c = BRepAdaptor_Curve(e)
        n = max(2, min(400, int(_kantenlaenge(e) / schritt) + 1))
        u0, u1 = c.FirstParameter(), c.LastParameter()
        if e.Orientation() == TopAbs_REVERSED:
            u0, u1 = u1, u0
        out += [c.Value(u0 + (u1 - u0) * k / n) for k in range(n)]
        ex.Next()
    return out


def _vereinfachen(pk, tol=0.05):
    """Geschlossenen Linienzug ausdünnen (Douglas-Peucker), Abweichung höchstens tol [mm]."""
    if len(pk) < 4:
        return pk

    def dp(a):
        if len(a) < 3:
            return a
        (x0, y0), (x1, y1) = a[0], a[-1]
        lg = math.hypot(x1 - x0, y1 - y0)
        ab = [abs((x1 - x0) * (y0 - y) - (x0 - x) * (y1 - y0)) / lg if lg > 1e-9 else math.hypot(x - x0, y - y0)
              for x, y in a[1:-1]]
        i = max(range(len(ab)), key=ab.__getitem__)
        if ab[i] <= tol:
            return [a[0], a[-1]]
        return dp(a[:i + 2])[:-1] + dp(a[i + 1:])
    j = max(range(len(pk)), key=lambda i: math.hypot(pk[i][0] - pk[0][0], pk[i][1] - pk[0][1]))
    return dp(pk[:j + 1])[:-1] + dp(pk[j:] + [pk[0]])[:-1]


def _blech_sonder(k, ba):
    """Innenkontur eines Blechs (_blech_kontur) mit Senkung bzw. Gewinde (blech_loch_art): Bohrung mit dem
    geschnittenen Ø, dazu Senk- bzw. Gewinde-Ø."""
    if not ba:
        return
    art_, dm, aussen = ba
    k.update(art="Bohrung", durchmesser=dm, schnittlaenge=round(math.pi * dm, 2))
    for x in ("laenge", "breite", "quer", "punkte", "radius", "abweichung"):
        k.pop(x, None)
    if art_ == "Senkung":
        k.update(senk_durchmesser=aussen, hinweis="Laser schneidet die Bohrung, Senkung ist Nacharbeit")
    else:
        k.update(gewinde=gewinde_aus_nenn(aussen, dm), gewinde_aussen=aussen,
                 hinweis="Gewinde im Modell: Laser schneidet das Kernloch")


BLECH_POLYGON_TOL = 0.02      # mm: freie Innenkonturen von Blechen als Polygon so genau (vorher 0,05)
BLECH_FORM_TOL = 0.05         # mm: so weit darf der Umriss von Kreis/Langloch/Rechteck abweichen


def _rechteck_abweichung(rel, a, b, r=0.0):
    """Größter Abstand der Punkte rel [(x, y)] um die Mitte vom Rechteck mit Halbmaßen a × b und Eckradius r."""
    r = max(0.0, min(r, a, b))
    hx, hy = a - r, b - r
    out = 0.0
    for x, y in rel:
        ux, uy = abs(x) - hx, abs(y) - hy
        out = max(out, abs(math.hypot(ux, uy) - r) if ux > 0 and uy > 0 else abs(max(ux, uy) - r))
    return out


def _blech_kontur(pts, schnitt=None):
    """Innenkontur eines Blechs aus ihren Punkten (x, y im Zuschnitt): Art, Maße, Mitte, Lage für den Blech-Editor.
    Bohrung / Langloch / Rechteck (mit Eckradius aus der Schnittlänge) längs oder quer, sonst Polygon (Eckpunkte um
    die Mitte). Ein Rechteck gilt nur, wenn der Umriss auf BLECH_FORM_TOL passt (Patrick 03.11.2026: „wirklich jede
    Kontur“, ein Rechteck mit R3 bzw. mit Fasen lag 1,2 bzw. 3,5 mm neben der STEP)."""
    form, (cx, cy), lage = _form_2d(pts)
    d = dict(x=round(cx, 2), y=round(cy, 2))
    gerade = min(lage % 90, 90 - lage % 90) < 0.5
    quer = gerade and 45 < lage % 180 < 135
    rechteck_r = None
    if form[0] == "Rechteck" and gerade:
        w = math.radians(lage)
        c, s_ = math.cos(w), math.sin(w)
        rel = [((x - cx) * c + (y - cy) * s_, -(x - cx) * s_ + (y - cy) * c) for x, y in pts]
        a, b = form[1] / 2, form[2] / 2
        r = 0.0
        if schnitt and 2 * (form[1] + form[2]) - schnitt > 0.2 * (8 - 2 * math.pi):
            r = min((2 * (form[1] + form[2]) - schnitt) / (8 - 2 * math.pi), a, b)
        for r_ in (0.0, r) if r else (0.0,):
            if _rechteck_abweichung(rel, a, b, r_) <= BLECH_FORM_TOL:
                rechteck_r = round(r_, 2)
                break
    if form[0] == "Kreis":
        d.update(art="Bohrung", durchmesser=round(form[1], 2))
    elif form[0] == "Langloch" and gerade:
        d.update(art="Langloch", laenge=round(form[1], 2), breite=round(form[2], 2), quer=quer)
    elif rechteck_r is not None:
        d.update(art="Rechteck", laenge=round(form[1], 2), breite=round(form[2], 2), quer=quer)
        if rechteck_r > 0:
            d["radius"] = rechteck_r
    else:
        pk = _vereinfachen(pts, BLECH_POLYGON_TOL)
        mx, my = sum(x for x, _ in pk) / len(pk), sum(y for _, y in pk) / len(pk)
        d.update(art="Polygon", x=round(mx, 2), y=round(my, 2),
                 punkte=[[round(x - mx, 2), round(y - my, 2)] for x, y in pk])
        el = _ellipse_2d(pts)
        if el is not None:
            # Ellipse (Patrick 05.11.2026): benannt mit Achsen und Drehung; gezeichnet und geschnitten wird der
            # Umriss der STEP als Polygon, so können ihn alle Editoren, DXF und 3D ohne eigene Art
            d.update(form="Ellipse", achsen=[round(2 * el[2], 2), round(2 * el[3], 2)], winkel=round(el[4], 1))
    return d


def _ellipse_2d(pts, tol=None):
    """Ellipse durch die Punkte eines geschlossenen Umrisses: (mx, my, a, b, Winkel der großen Achse in °) mit
    a ≥ b, wenn jeder Punkt höchstens tol (BLECH_FORM_TOL) radial neben der Ellipse liegt, sonst None (auch für
    Kreise: die sind Bohrungen)."""
    tol = BLECH_FORM_TOL if tol is None else tol
    if len(pts) < 12:
        return None
    n = len(pts)
    mx, my = sum(x for x, _ in pts) / n, sum(y for _, y in pts) / n
    sxx = sum((x - mx) ** 2 for x, _ in pts) / n
    syy = sum((y - my) ** 2 for _, y in pts) / n
    sxy = sum((x - mx) * (y - my) for x, y in pts) / n
    w = 0.5 * math.atan2(2 * sxy, sxx - syy)
    c, s_ = math.cos(w), math.sin(w)
    rel = [((x - mx) * c + (y - my) * s_, -(x - mx) * s_ + (y - my) * c) for x, y in pts]
    # Mitte aus dem Hüllrechteck im Achsensystem (Punkte liegen nicht gleichmäßig verteilt)
    u0, u1 = min(u for u, _ in rel), max(u for u, _ in rel)
    v0, v1 = min(v for _, v in rel), max(v for _, v in rel)
    a, b = (u1 - u0) / 2, (v1 - v0) / 2
    du, dv = (u0 + u1) / 2, (v0 + v1) / 2
    if b <= 0.5 or a <= 0.5 or abs(a - b) <= tol:
        return None
    for u, v in rel:
        u, v = u - du, v - dv
        r = math.hypot(u, v)
        if r < 1e-9:
            return None
        cw, sw_ = u / r, v / r
        r_ell = a * b / math.sqrt((b * cw) ** 2 + (a * sw_) ** 2)
        if abs(r - r_ell) > tol:
            return None
    cx, cy = mx + du * c - dv * s_, my + du * s_ + dv * c
    if a < b:
        a, b, w = b, a, w + math.pi / 2
    return cx, cy, a, b, math.degrees(w) % 180


def blech_kontur_abweichung(k, pts):
    """Gegenprobe Blech (Patrick 03.11.2026): größter Abstand der gemessenen Punkte [(x, y)] im Zuschnitt von der
    Kontur k, wie der Blech-Editor sie zeichnet (Bohrung, Langloch, Rechteck mit Radius, Polygon) [mm] oder None."""
    art, cx, cy = k.get("art"), float(k.get("x") or 0), float(k.get("y") or 0)
    rel = [(x - cx, y - cy) for x, y in pts]
    if art == "Bohrung" and k.get("durchmesser"):
        r = float(k["durchmesser"]) / 2
        return max(abs(math.hypot(x, y) - r) for x, y in rel)
    if art in ("Langloch", "Rechteck") and k.get("laenge") and k.get("breite"):
        a, b = float(k["laenge"]) / 2, float(k["breite"]) / 2
        if k.get("quer"):
            rel = [(y, x) for x, y in rel]
        return _rechteck_abweichung(rel, a, b, b if art == "Langloch" else float(k.get("radius") or 0))
    if art == "Polygon" and len(k.get("punkte") or ()) >= 3:
        pk = [(float(x), float(y)) for x, y in k["punkte"]]
        strecken = [(x0, y0, x1, y1) for (x0, y0), (x1, y1) in zip(pk, pk[1:] + pk[:1])]
        return max(min(_abst_strecke(x, y, s_) for s_ in strecken) for x, y in rel)
    return None


def blech_loch_art(solid, haupt, dicke, draht):
    """Senkung bzw. ausmodelliertes Gewinde an einer Innenkontur (Draht der Hauptfläche) eines Blechs: (Art, Ø, Senk-
    bzw. Außen-Ø) wie bohrung_art oder None. Die Flächen der Bohrung werden von den Kanten des Drahts aus gesammelt
    (ohne die beiden Hauptebenen); als Außenseite gilt die Seite mit dem größeren Rand (Senkung von der Hauptfläche
    oder von der Gegenseite, Patrick 28.10.2026)."""
    pl = _ebene(haupt)
    if pl is None:
        return None
    n, o = pl.Axis().Direction(), pl.Location()

    def hoehe(p):
        return (p.X() - o.X()) * n.X() + (p.Y() - o.Y()) * n.Y() + (p.Z() - o.Z()) * n.Z()

    def in_hauptebene(f):
        e = _ebene(f)
        if e is None or abs(abs(e.Axis().Direction().Dot(n)) - 1) > 1e-6:
            return False
        h = abs(hoehe(e.Location()))
        return h < 0.01 or abs(h - dicke) < 0.01
    kf = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(solid, TopAbs_EDGE, TopAbs_FACE, kf)
    gesehen, stapel, flaechen = TopTools_IndexedMapOfShape(), [], []
    for e in _liste(draht, TopAbs_EDGE):
        if kf.Contains(e):
            stapel += [f for f in kf.FindFromKey(e)]
    while stapel and len(flaechen) < 200:
        f = stapel.pop()
        if gesehen.Contains(f) or f.IsSame(haupt) or in_hauptebene(f):
            continue
        gesehen.Add(f)
        flaechen.append(f)
        for e in _liste(f, TopAbs_EDGE):
            if kf.Contains(e):
                stapel += [g for g in kf.FindFromKey(e) if not gesehen.Contains(g)]
    if not flaechen or len(flaechen) >= 200:
        return None
    seiten = {0: [], 1: []}
    for f in flaechen:
        for e in _liste(f, TopAbs_EDGE):
            hs = [hoehe(p) for p in _punkte_kanten([e], 2.0)]
            if all(abs(h) < 0.01 for h in hs):
                seiten[0].append(e)
            elif all(abs(abs(h) - dicke) < 0.01 for h in hs):
                seiten[1].append(e)
    if not seiten[0] or not seiten[1]:
        return None

    def rand(kanten):
        b = Bnd_Box()
        for e in kanten:
            BRepBndLib.AddOptimal_s(e, b, False, False)
        return b.SquareExtent()
    aussen = max(seiten.values(), key=rand)
    ba = bohrung_art(flaechen, aussen, rohr=False)
    return ba if ba and ba[0] in ("Senkung", "Gewinde") else None


def _im_polygon(p, poly):
    x, y, innen = p[0], p[1], False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            innen = not innen
    return innen


def _blech_vertiefung(solid, ax0, dicke, draht):
    """Tiefe [mm] einer nicht durchgehenden Kontur (Gravur/Vertiefung) eines ebenen Blechs, oder None = durchgehend
    (Patrick 16.11.2026: Gravuren am Blech wurden als Innenkontur geschnitten bzw. gar nicht erkannt). Geprüft wird
    ein Punkt innerhalb der Kontur in halber Dicke: liegt dort Material, geht sie nicht durch; die Tiefe dann als
    erste Stelle mit Material (halbiert auf 0,02 mm)."""
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN
    pk = [(p.X(), p.Y()) for p in _draht_punkte(_transformiere(draht, ax0), 0.2)]
    if len(pk) < 3:
        return None
    kand = [(sum(x for x, _ in pk) / len(pk), sum(y for _, y in pk) / len(pk))]
    for (x1, y1), (x2, y2) in list(zip(pk, pk[1:] + pk[:1]))[::max(1, len(pk) // 24)]:
        lg = math.hypot(x2 - x1, y2 - y1)
        if lg > 1e-6:
            mx, my, nx, ny = (x1 + x2) / 2, (y1 + y2) / 2, -(y2 - y1) / lg, (x2 - x1) / lg
            kand += [(mx + 0.05 * nx, my + 0.05 * ny), (mx - 0.05 * nx, my - 0.05 * ny)]
    innen = next((q for q in kand if _im_polygon(q, pk)), None)
    if innen is None:
        return None
    o, xd, yd, zd = ax0.Location(), ax0.XDirection(), ax0.YDirection(), ax0.Direction()

    def material(h):
        p = gp_Pnt(o.X() + innen[0] * xd.X() + innen[1] * yd.X() + h * zd.X(),
                   o.Y() + innen[0] * xd.Y() + innen[1] * yd.Y() + h * zd.Y(),
                   o.Z() + innen[0] * xd.Z() + innen[1] * yd.Z() + h * zd.Z())
        return BRepClass3d_SolidClassifier(solid, p, 1e-6).State() == TopAbs_IN
    for seite in (-1.0, 1.0):
        if material(seite * dicke / 2):
            a, b = 0.0, dicke / 2           # a: kein Material, b: Material
            while b - a > 0.02:
                m = (a + b) / 2
                a, b = (a, m) if material(seite * m) else (m, b)
            return round(b, 2)
    return None


def _ebene_abstand(f, face, n):
    p, o = BRepAdaptor_Surface(f).Plane().Location(), BRepAdaptor_Surface(face).Plane().Location()
    return abs((p.X() - o.X()) * n.X() + (p.Y() - o.Y()) * n.Y() + (p.Z() - o.Z()) * n.Z())


def _blech_vertiefung_aussen(solid, ax0, dicke, draht):
    """Tiefe der Vertiefung direkt außerhalb des Rands draht einer Insel (Punkt knapp außen in halber Tiefe ohne
    Material, an der Oberfläche auch ohne), oder None, wenn außen Material ist (kein Gravurrand)."""
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_OUT
    pk = [(p.X(), p.Y()) for p in _draht_punkte(_transformiere(draht, ax0), 0.2)]
    if len(pk) < 3:
        return None
    o, xd, yd, zd = ax0.Location(), ax0.XDirection(), ax0.YDirection(), ax0.Direction()

    def frei(q, h):
        p = gp_Pnt(o.X() + q[0] * xd.X() + q[1] * yd.X() + h * zd.X(), o.Y() + q[0] * xd.Y() + q[1] * yd.Y() + h * zd.Y(),
                   o.Z() + q[0] * xd.Z() + q[1] * yd.Z() + h * zd.Z())
        return BRepClass3d_SolidClassifier(solid, p, 1e-6).State() == TopAbs_OUT
    (x1, y1), (x2, y2) = pk[0], pk[1]
    lg = math.hypot(x2 - x1, y2 - y1) or 1.0
    mx, my, nx, ny = (x1 + x2) / 2, (y1 + y2) / 2, -(y2 - y1) / lg, (x2 - x1) / lg
    for q in ((mx + 0.05 * nx, my + 0.05 * ny), (mx - 0.05 * nx, my - 0.05 * ny)):
        if _im_polygon(q, pk):
            continue
        # Ebene der Insel: Hauptseite (0) oder Gegenseite (± Dicke); hin = Richtung von dort ins Material
        for h0, hin in ((0.0, -1.0), (0.0, 1.0), (dicke, -1.0), (-dicke, 1.0)):
            if not frei(q, h0 + hin * 0.01) or frei(q, h0 + hin * dicke / 2):
                continue
            a, b = 0.0, dicke / 2
            while b - a > 0.02:
                m = (a + b) / 2
                a, b = (m, b) if frei(q, h0 + hin * m) else (a, m)
            return round(b, 2)
    return None


def _gegenflaeche(solid, face, n, dicke, inseln=None):
    """Ebene Gegenseite der Hauptfläche (parallel, im Abstand der Dicke, die größte) oder None. inseln (Liste): dazu
    die übrigen Flächen in der Ebene der Haupt- oder Gegenseite (Insel in einer Ringgravur: ihr Rand ist Gravur)."""
    s0 = BRepAdaptor_Surface(face)
    if s0.GetType() != GeomAbs_Plane:     # Hauptfläche als Freiform (z. B. BSpline): ohne Gegenseite
        return None
    o0, best, eben = s0.Plane().Location(), None, []
    for f in _liste(solid, TopAbs_FACE):
        f = TopoDS.Face(f)
        if f.IsSame(face):
            continue
        s = BRepAdaptor_Surface(f)
        if s.GetType() != GeomAbs_Plane:
            continue
        pl = s.Plane()
        d = pl.Axis().Direction()
        if abs(abs(d.X() * n.X() + d.Y() * n.Y() + d.Z() * n.Z()) - 1) > 1e-6:
            continue
        p = pl.Location()
        ab = abs((p.X() - o0.X()) * n.X() + (p.Y() - o0.Y()) * n.Y() + (p.Z() - o0.Z()) * n.Z())
        if ab < 0.01:
            eben.append(f)
        if abs(ab - dicke) < 0.01:
            eben.append(f)
            a = _flaeche(f)
            if best is None or a > best[0]:
                best = (a, f)
    if inseln is not None:
        inseln += [f for f in eben if best is None or not f.IsSame(best[1])]
    return best[1] if best else None


def _blech_daten(solid, fl):
    """Maße eines ebenen Blechs in der Hauptebene: Länge/Breite (kleinstes umschreibendes Rechteck der Außenkontur),
    Kontur rechteckig/frei, Innenkonturen und Bohrungen, Längsseiten gerade (für die Abgrenzung zum Flachstahl).
    Dazu das System ax3 (Z = Länge, X = Breite, Y = Normale) für die 3D-Ansicht."""
    from OCP.BRepTools import BRepTools
    face = TopoDS.Face(fl["hauptflaeche"])
    n = fl["richtung"]
    ax0 = gp_Ax3(fl["mitte"], n)
    aussen = BRepTools.OuterWire_s(face)
    lok = _transformiere(aussen, ax0)
    st = _strecken(lok)
    pts = [(x, y) for x1, y1, x2, y2 in st for x, y in ((x1, y1), (x2, y2))]
    w = _min_rechteck(pts)
    c, s_ = math.cos(w), math.sin(w)
    us = [x * c + y * s_ for x, y in pts]
    vs = [-x * s_ + y * c for x, y in pts]
    laenge, breite = max(us) - min(us), max(vs) - min(vs)
    if breite > laenge:      # _min_rechteck liefert die Richtung der längeren Seite; zur Sicherheit
        laenge, breite = breite, laenge
        c, s_ = -s_, c
        us, vs = vs, [-u for u in us]
    # Längsseiten: gerade Abschnitte auf den beiden langen Seiten des Rechtecks
    seiten = [0.0, 0.0]
    for x1, y1, x2, y2 in st:
        v1, v2 = -x1 * s_ + y1 * c, -x2 * s_ + y2 * c
        lg = math.hypot(x2 - x1, y2 - y1)
        for k, grenze in enumerate((min(vs), max(vs))):
            if abs(v1 - grenze) < 0.05 and abs(v2 - grenze) < 0.05:
                seiten[k] += lg
    mf = BRepBuilderAPI_MakeFace(aussen, True)
    flaeche_aussen = _flaeche(mf.Face()) if mf.IsDone() else laenge * breite
    innen = [TopoDS.Wire(d) for d in _liste(face, TopAbs_WIRE) if not d.IsSame(aussen)]
    # Gravur/Vertiefung auf der Hauptfläche (nicht durchgehend) und auf der Gegenseite: nie im Schneidweg
    gravuren = []
    for d in list(innen):
        tief = _blech_vertiefung(solid, ax0, fl["dicke"], d)
        if tief is not None:
            innen.remove(d)
            gravuren.append((d, tief, "oben"))
    inseln = []
    gegen = _gegenflaeche(solid, face, n, fl["dicke"], inseln)
    for f in inseln:            # Rand einer Insel (Innenteil einer Ringgravur, Buchstaben wie O/A): Gravur
        tief = _blech_vertiefung_aussen(solid, ax0, fl["dicke"], BRepTools.OuterWire_s(f))
        if tief is not None:
            gravuren.append((BRepTools.OuterWire_s(f), tief, "oben" if _ebene_abstand(f, face, n) < 0.01 else "unten"))
    if gegen is not None:
        aussen_g = BRepTools.OuterWire_s(gegen)
        for d in _liste(gegen, TopAbs_WIRE):
            if not d.IsSame(aussen_g):
                tief = _blech_vertiefung(solid, ax0, fl["dicke"], TopoDS.Wire(d))
                if tief is not None:
                    gravuren.append((TopoDS.Wire(d), tief, "unten"))
    bohrungen, innen_liste, innen_laenge, lage, senkungen, sonder = {}, [], 0.0, [], {}, {}
    for d in innen:
        lg = _draht_laenge(d)
        dm = _wire_kreis(d)
        ba = blech_loch_art(solid, face, fl["dicke"], d)
        if ba:      # Senkung/Gewinde: geschnitten wird der kleinste Ø (Bohrung bzw. Kernloch)
            dm, lg = ba[1], math.pi * ba[1]
            if ba[0] == "Senkung":
                senkungen[(ba[1], ba[2])] = senkungen.get((ba[1], ba[2]), 0) + 1
            sonder[len(lage)] = ba
        innen_laenge += lg
        if dm is not None:
            bohrungen[dm] = bohrungen.get(dm, 0) + 1
        b = Bnd_Box()
        BRepBndLib.AddOptimal_s(d, b, False, False)
        q0, q1 = b.CornerMin(), b.CornerMax()
        hm = ba[1] if ba else max(q1.X() - q0.X(), q1.Y() - q0.Y(), q1.Z() - q0.Z())
        innen_liste.append((round(hm, 2), round(lg, 2)))
        lage.append((d, lg))
    # System für die 3D-Ansicht und Lage in der Datei: Z = Längsrichtung, Y = Normale der Hauptfläche
    xd, yd = ax0.XDirection(), ax0.YDirection()
    lr = _vec(xd).Multiplied(c).Added(_vec(yd).Multiplied(s_))
    ax3 = gp_Ax3(fl["mitte"], gp_Dir(lr.X(), lr.Y(), lr.Z()), gp_Dir(_vec(n).Crossed(lr).X(), _vec(n).Crossed(lr).Y(),
                                                                       _vec(n).Crossed(lr).Z()))
    rechteckig = abs(flaeche_aussen - laenge * breite) <= 0.002 * laenge * breite and \
        abs(_draht_laenge(aussen) - 2 * (laenge + breite)) <= UMFANG_RECHTECK_TOL   # wie step_abwicklung
    # Lage im Zuschnitt: x längs ab der linken, y quer ab der unteren Kante des Hüllrechtecks [mm]
    u0, v0 = min(us), min(vs)

    def zuschnitt(draht):
        pk = [(p.X(), p.Y()) for p in _draht_punkte(_transformiere(draht, ax0))]
        return [(x * c + y * s_ - u0, -x * s_ + y * c - v0) for x, y in pk]
    konturen_lage = []
    for i, (d, lg) in enumerate(lage):
        try:
            pk = zuschnitt(d)
            k = _blech_kontur(pk, lg)
            ab = blech_kontur_abweichung(k, pk)
            if ab is not None:
                k["abweichung"] = round(ab, 3)
        except (ValueError, ZeroDivisionError, IndexError):
            # nie still weglassen (Patrick 03.11.2026): als sonstige Kontur mit Schnittlänge an ihrer Stelle
            try:
                pk = zuschnitt(d)
                k = dict(x=round(sum(x for x, _ in pk) / len(pk), 2), y=round(sum(y for _, y in pk) / len(pk), 2))
            except (ValueError, ZeroDivisionError, IndexError):
                k = dict(x=0.0, y=0.0)
            k.update(art="Kontur", hinweis="Form nicht erkannt, nur Schnittlänge übernommen – bitte prüfen")
        k["schnittlaenge"] = round(lg, 2)
        _blech_sonder(k, sonder.get(i))
        konturen_lage.append(k)
    gravur_laenge = 0.0
    for d, tief, seite in gravuren:
        try:
            pk = zuschnitt(d)
        except (ValueError, ZeroDivisionError, IndexError):
            continue
        if len(pk) < 2:
            continue
        lg = _draht_laenge(d)
        gravur_laenge += lg
        cx, cy = (min(x for x, _ in pk) + max(x for x, _ in pk)) / 2, (min(y for _, y in pk) + max(y for _, y in pk)) / 2
        zug = [[round(x - cx, 3), round(y - cy, 3)] for x, y in _vereinfachen(pk, 0.02)]
        konturen_lage.append(dict(art="Gravur", gravur=True, x=round(cx, 2), y=round(cy, 2), schnittlaenge=round(lg, 2),
                                  tiefe=tief, seite=seite, linien=[zug + zug[:1]],
                                  hinweis="nicht durchgehend (Gravur/Vertiefung), nicht im Schneidweg"))
    aussen_punkte = None
    if not rechteckig:
        try:
            aussen_punkte = [[round(x, 2), round(y, 2)] for x, y in _vereinfachen(zuschnitt(aussen))]
        except (ValueError, ZeroDivisionError, IndexError):
            aussen_punkte = None
    return dict(laenge=laenge, breite=breite, dicke=fl["dicke"], flaeche_aussen=flaeche_aussen,
                flaeche_netto=_flaeche(face), umfang_aussen=_draht_laenge(aussen), umfang_innen=innen_laenge,
                innen=len(innen), bohrungen=dict(sorted(bohrungen.items())), innen_liste=innen_liste,
                gravur=round(gravur_laenge, 2), gravur_konturen=len(gravuren),
                senkungen=[[d_, dd_, n_] for (d_, dd_), n_ in sorted(senkungen.items())],
                kontur="rechteckig" if rechteckig else "frei", laengsseiten_gerade=min(seiten) >= 0.8 * laenge,
                konturen_lage=konturen_lage, aussen_punkte=aussen_punkte, ax3=ax3)


def ist_flachstahl(laenge, breite, laengsseiten_gerade, flach_bis=FLACHSTAHL_BIS):
    """Abgrenzung Flachstahl/Blech (Frage 1 a): stabförmig, schmal, gerade Längsseiten."""
    return laengsseiten_gerade and breite <= flach_bis + 1e-6 and laenge >= FLACHSTAHL_LAENGE * breite - 1e-6


def fingerabdruck(b):
    """Geometrie-Fingerabdruck eines Blechs für den Dublettenvergleich (gerundete Kennwerte als Text)."""
    bo = ",".join(f"{d:g}x{n}" for d, n in b.get("bohrungen", {}).items())
    return (f"{b['dicke']:.1f}|{b['laenge']:.0f}|{b['breite']:.0f}|{b.get('flaeche_netto', 0):.0f}|"
            f"{b.get('umfang_aussen', 0) + b.get('umfang_innen', 0):.0f}|{b.get('innen', 0)}|{bo}")


def _blech_teil(solid, datei, koerper, fl, volumen, netz, daten=None):
    """Teil für ein ebenes oder gekantetes Blech."""
    t = Teil(datei=datei, koerper=koerper)
    d = fl["dicke"]
    if fl["art"] == "eben":
        b = daten or _blech_daten(solid, fl)
        ax3 = b.pop("ax3")
        t.bauteiltyp = t.profilform = "Blech"
        t.abm_a, t.abm_b, t.wandstaerke, t.laenge = b["laenge"], b["breite"], d, b["laenge"]
        if fl.get("anbauten"):
            t.hinweise.append(f"Aufgesetzte Kleinteile ({100 * fl['anbauten']:.0f} % des Volumens, z. B. Einpressmuttern/"
                              "-bolzen): Blech ohne sie gemessen, Anbauteile als Zukauf prüfen")
        if fl.get("fasen"):
            t.hinweise.append(f"Kanten mit Fasen ({fl['fasen']} Richtungen, z. B. Schweißfase): Zuschnitt nach der größeren "
                              "Hauptfläche, Fasen als Zusatzarbeit prüfen")
        t.bohrungen, t.innen_liste, t.innen_konturen = b["bohrungen"], b["innen_liste"], b["innen"]
        t.gravur, t.gravur_konturen = b.get("gravur") or 0.0, b.get("gravur_konturen") or 0
        t.senkungen = {(d_, dd_): n_ for d_, dd_, n_ in b.get("senkungen") or ()}
        t.innen, t.konturen = b["umfang_innen"], 1 + b["innen"]
        t.schneidweg = b["umfang_aussen"] + b["umfang_innen"]
        t.sicherheit.update(profil="sicher", laenge="sicher", wandstaerke="sicher", konturen="nicht ausgewertet")
        # laengsseiten_gerade bleibt (ab 0.9.249): das Programm bietet Flachstahl nur an, wenn die Größe passt
    else:
        # Außenmaße im System der Hauptfläche: Grundriss = kleinstes umschreibendes Rechteck, Höhe = senkrecht dazu
        ax0 = gp_Ax3(fl["mitte"], fl["richtung"])
        lok0 = _transformiere(solid, ax0)
        pts = [(x, y) for x1, y1, x2, y2 in _strecken(lok0, 2.0) for x, y in ((x1, y1), (x2, y2))]
        w = _min_rechteck(pts)
        c, s_ = math.cos(w), math.sin(w)
        us, vs = [x * c + y * s_ for x, y in pts], [-x * s_ + y * c for x, y in pts]
        z0, z1 = _z_bereich(lok0)
        masse = sorted((max(us) - min(us), max(vs) - min(vs), z1 - z0), reverse=True)
        t.bauteiltyp = t.profilform = "Blech gekantet"
        t.abm_a, t.abm_b, t.wandstaerke, t.laenge = masse[0], masse[1], d, masse[0]
        b = dict(laenge=masse[0], breite=masse[1], hoehe=masse[2], dicke=d, kontur="gekantet",
                 abwicklung_flaeche=volumen / d, flaeche_netto=volumen / d, umfang_aussen=0.0, umfang_innen=0.0,
                 innen=0, bohrungen={}, innen_liste=[])
        abw = fl.get("abwicklung")
        if abw is None:
            from step_abwicklung import abwickeln
            try:
                abw = abwickeln(solid, d)
            except Exception as e:  # ohne Abwicklung bleibt es bei den Außenmaßen
                abw = dict(fehler=str(e))
        if "fehler" not in abw:
            # Abwicklung (STEP-JSON 1.12): Zuschnitt, Schenkel, Biegelinien, Innenkonturen mit Lage, Schneidweg
            b.update(abwicklung_flaeche=abw["flaeche_netto"], flaeche_netto=abw["flaeche_netto"],
                     umfang_aussen=abw["umfang_aussen"], umfang_innen=abw["umfang_innen"], innen=abw["innen"],
                     bohrungen=abw["bohrungen"], innen_liste=abw["innen_liste"], konturen_lage=abw["konturen_lage"],
                     aussen_punkte=abw["aussen_punkte"], abwicklung=dict(
                         laenge=round(abw["laenge"], 2), breite=round(abw["breite"], 2), kantlaenge=abw["kantlaenge"],
                         schenkel=abw["schenkel"], biegelinien=abw["biegelinien"], kantungen=abw["kantungen"],
                         mehrachsig=abw["mehrachsig"], scharf=abw["scharf"], k_faktor=abw["k_faktor"],
                         **({"praegungen": abw["praegungen"]} if abw.get("praegungen") else {})))
            t.innen, t.innen_konturen, t.innen_liste = abw["umfang_innen"], abw["innen"], abw["innen_liste"]
            t.bohrungen, t.konturen = abw["bohrungen"], 1 + abw["innen"]
            t.schneidweg = abw["umfang_aussen"] + abw["umfang_innen"]
            t.sicherheit.update(profil="wahrscheinlich", laenge="wahrscheinlich", wandstaerke="sicher",
                                konturen="sicher" if not abw["hinweise"] else "wahrscheinlich")
            art = "mehrachsig gekantet" if abw["mehrachsig"] else "gekantet"
            t.hinweise.append(f"Kantteil ({art}, {abw['kantungen']} Kantung{'en' if abw['kantungen'] != 1 else ''}): "
                              f"Zuschnitt {abw['laenge']:.1f} × {abw['breite']:.1f} mm (k = {abw['k_faktor']:g}), "
                              "Abwicklung prüfen")
            t.hinweise += abw["hinweise"]
        else:
            t.sicherheit.update(profil="wahrscheinlich", laenge="wahrscheinlich", wandstaerke="sicher",
                                konturen="nicht ausgewertet")
            t.abwicklung_fehler = abw["fehler"]    # step_arten: Bleche stoßen aneinander (mehrere Teile)
            t.hinweise.append(f"Gekantetes Blech: Außenmaße {masse[0]:.1f} × {masse[1]:.1f} × {masse[2]:.1f} mm, "
                              f"Abwicklung ca. {volumen / d / 1e6:.4f} m² (ohne Biegefaktor), Zuschnitt prüfen "
                              f"({abw['fehler']})")
        lr = _vec(ax0.XDirection()).Multiplied(c).Added(_vec(ax0.YDirection()).Multiplied(s_))
        ax3 = gp_Ax3(fl["mitte"], gp_Dir(lr.X(), lr.Y(), lr.Z()), fl["richtung"])
    b["volumen"] = volumen
    b["fingerabdruck"] = fingerabdruck(b)
    ell = [k["achsen"] for k in b.get("konturen_lage") or () if k.get("form") == "Ellipse"]
    if ell:
        t.hinweise.append(f"{len(ell)} Ellipse{'n' if len(ell) != 1 else ''} ("
                          + ", ".join(f"{a:g} × {c:g}".replace(".", ",") for a, c in ell[:4])
                          + (" …" if len(ell) > 4 else "") + " mm): als Polygon mit dem Umriss der STEP übernommen")
    t.blech = b
    t.flaeche = 0.0       # kein Profilquerschnitt
    lok = _transformiere(solid, ax3)
    zmin, _ = _z_bereich(lok)
    dz, p = ax3.Direction(), _global(ax3, 0, 0, zmin)
    t.achse_global, t.ende_a_global = (dz.X(), dz.Y(), dz.Z()), (p.X(), p.Y(), p.Z())
    x = ax3.XDirection()
    t.x_global = (x.X(), x.Y(), x.Z())
    if netz:
        faces = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(lok, TopAbs_FACE, faces)
        t.netz = dreiecksnetz(lok, faces, {i: "A" for i in range(1, faces.Extent() + 1)}, [], zmin, t.abm_a,
                              voll=True)
    return t


def analysiere(solid, datei="", koerper=1, netz=False, flach_bis=FLACHSTAHL_BIS, aus_programm=False):
    """Messung eines Körpers (_analysiere); ein offen gezeichnetes Quadrat-/Rechteckrohr (U offen, C mit Schlitz,
    Kantteil mit einer Lasche) wird zusätzlich als Rohr mit Stegen an den Enden gemessen (t.geschlossen,
    step_offenes_rohr, Patrick 25.10.2026); das Programm wählt, welche Messung gilt. Eine Längsnaht ohne Spalt
    (Rohr als gebogenes Blech gezeichnet, step_naht_zu) wird für die Messung geschlossen; ein eingeschnittenes, mit
    Radius gebogenes Rohr wird abgewickelt (step_kerbbiegen). aus_programm: Körper aus einem Maschinenprogramm
    (info["aus_programm"] von step_lst, step_blm, step_tubx) – ohne Nahtsuche."""
    try:        # eingeschnitten und mit Radius gebogen (step_kerbbiegen): als gerades Rohr abwickeln, aus dem Körper wie
        # in der STEP (vor dem Schließen von Nähten: die Schnittkanten der Kerben stoßen dort nur aneinander)
        import step_kerbbiegen
        t = step_kerbbiegen.messen(solid, datei, koerper, netz)
    except Exception:  # Abwicklung darf die Messung nie verhindern
        t = None
    if t is not None:
        return t
    naht_zu = 0
    try:
        # Körper aus Maschinenprogrammen (LST, BPF, ARTUBE, TUBX) baut das Programm selbst als Rohr: eine Blechnaht
        # ohne Spalt gibt es dort nicht (Importengine 2.0: LST 10186133 P20 suchte 108 s, fand nichts)
        if not aus_programm:
            import step_naht_zu
            solid, naht_zu = step_naht_zu.schliessen(solid)
    except Exception:  # Schließen darf die Messung nie verhindern
        naht_zu = 0
    t = _analysiere_naht(solid, datei, koerper, netz, flach_bis)
    if t is not None and t.bauteiltyp == "Profil" and not t.knick_schenkel and \
            any("Rohrquerschnitt nur in" in h for h in t.hinweise):
        _gebogen_melden(solid, t)
    if naht_zu and t is not None:
        t.hinweise.append(f"Naht ohne Spalt ({naht_zu} Stelle{'n' if naht_zu > 1 else ''}, Blechmodell) für die Messung "
                          "geschlossen, Konturen wie in der STEP")
    return t


def _gebogen_melden(solid, t):
    """Rohr in Schenkeln gebogen bzw. geknickt (Knickrahmen erkannt), aber nicht in gerade Stücke teilbar, z. B.
    eingeschnitten und mit großem Radius gebogen (Patrick 17.11.2026, Bend_Profile_Long): kein gerades Rohr – Länge
    unsicher, deutlicher Hinweis statt einer falschen Länge ohne Warnung."""
    try:
        from step_knickrahmen import erkennen
        r = erkennen(solid)
    except Exception:  # nur ein Hinweis
        return
    if r is None:
        return
    t.sicherheit["laenge"] = "unsicher"
    t.hinweise.insert(0, "Gebogenes Rohr erkannt (mit Radius gebogen bzw. eingeschnitten und geknickt): Abwicklung "
                         "(gestreckte Länge, Konturen) nicht möglich – Länge und Konturen von Hand prüfen")


def _analysiere_naht(solid, datei, koerper, netz, flach_bis):
    g = _normteil(solid, datei, koerper)
    if g is None:
        g = _gewindeteil(solid, datei, koerper)
    if g is not None:
        return _arten_ergaenzen(solid, g)
    try:
        t = _analysiere(solid, datei, koerper, netz, flach_bis)
    except Exception:
        t = _drehfraes(solid, None, datei, koerper)     # nicht messbar: vielleicht ein Frästeil
        if t is None:
            raise
        t.art_grund, t.art_regel = (t.drehfraes or {}).get("text") or t.profilform, "Dreh-/Frästeil"
        return _arten_ergaenzen(solid, t)
    d = _drehfraes(solid, t, datei, koerper)     # Dreh- oder Frästeil: Zukaufteil (Patrick 03.11.2026)
    d = d if d is not None and d is not t else None
    # Zentrale Art-Entscheidung (Patrick 04.11.2026): erst die Kantteil-Regeln, dann die Regelliste step_arten.REGELN
    # (ein Kantteil mit Biegeradien wird nie Dreh-/Frästeil); die anderen Arten bleiben wählbar
    from step_arten import entscheiden
    w = entscheiden(t, d)
    if w is d:
        return _arten_ergaenzen(solid, d)
    k = _analysiere_profil(solid, t, datei, koerper, netz)
    if k is not t:      # Kantteil-Regeln haben getauscht: Grund und verworfene Arten gehen mit
        k.art_grund, k.art_regel = (k.art_grund if (k.offene_seite or {}).get("ringe_step") else t.art_grund), \
            t.art_regel
        k._verworfen = getattr(t, "_verworfen", None)
    return _arten_ergaenzen(solid, k)


def _normteil(solid, datei, koerper):
    """Kugel oder Schraube/Gewindestange mit Sechskant (step_drehfraes.normteil): Normteil zum Zukaufen, keine
    Profilmessung (A4 Prüfsammlung, Patrick 07.11.2026: Kugeln waren Rundstahl, Gewindestangen mit Muttern Rundrohr).
    Sonst None."""
    try:
        import step_drehfraes as df
        n = 0
        ex = TopExp_Explorer(solid, TopAbs_FACE)
        while ex.More():
            n += 1
            if n > df.NORMTEIL_FLAECHEN_MAX:
                return None
            ex.Next()
        t = df.normteil_teil(solid, datei, koerper)
    except Exception:  # Vorprüfung darf die Messung nie verhindern
        return None
    if t is not None:
        t.art_grund, t.art_regel = t.drehfraes["text"], "Normteil"
    return t


def _gewindeteil(solid, datei, koerper):
    """Mutter, Gewindestange o. ä. mit modelliertem Gewinde (step_drehfraes.gewinde): gleich als Drehteil, ohne die
    Profilsuche, die die Gewindeflanken (Freiformflächen) minutenlang schneidet und doch kein Profil findet (0003-400-001,
    Patrick 06.11.2026: 18 solche Körper, je 2–26 Minuten). Vereinfacht gemessen: Ampel gelb. Sonst None."""
    try:
        from OCP.GeomAbs import GeomAbs_BSplineSurface, GeomAbs_BezierSurface, GeomAbs_OffsetSurface
        import step_drehfraes as df
        n = frei = 0
        ex = TopExp_Explorer(solid, TopAbs_FACE)
        while ex.More():
            n += 1
            if n > df.GEWINDE_FLAECHEN_MAX:
                return None
            if BRepAdaptor_Surface(TopoDS.Face(ex.Current())).GetType() in (
                    GeomAbs_BSplineSurface, GeomAbs_BezierSurface, GeomAbs_OffsetSurface):
                frei += 1
            ex.Next()
        if frei < df.GEWINDE_FREI_MIN:
            return None
        info = df.drehteil(df.flaechen(solid))
        if info is None or not any("gewinde" in m and "modelliert" in m for m in info["merkmale"]):
            return None
        t = df.pruefen(solid, None, datei, koerper)
    except Exception:  # Vorprüfung darf die Messung nie verhindern
        return None
    if t is None or t.bauteiltyp != df.DREHTEIL:
        return None
    t.sicherheit["profil"] = "unsicher"
    t.hinweise.append(f"{t.drehfraes['text']}: vereinfacht gemessen (Gewinde modelliert, ohne Profilsuche) – prüfen")
    t.art_grund, t.art_regel = t.drehfraes["text"], "Dreh-/Frästeil"
    return t


def _arten_ergaenzen(solid, t):
    """Pool der Arten (step_arten.ergaenzen); ein Fehler lässt die Messung unverändert."""
    try:
        from step_arten import entscheiden, ergaenzen, nachregeln
        if not t.art_regel:
            t = entscheiden(t, None)
        return nachregeln(ergaenzen(solid, t), solid)
    except Exception:  # die Zusatzmessungen dürfen die Messung nie verhindern
        return t


def _analysiere_profil(solid, t, datei, koerper, netz):
    """Rohr/Profil ohne Dreh-/Frästeil: virtuelle Stege, offen gezeichnetes Rohr, Kantteil-Regeln."""
    if STEGE:           # vom Programm gewähltes größeres Profil: Winkel/U als virtuelles Bauteil mit Stegen
        try:
            from step_schenkel import mit_stegen, ziel_lesen
            v = mit_stegen(solid, t, ziel_lesen(STEGE), datei, koerper, netz)
        except Exception:  # dann gilt die Messung wie gezeichnet (das Programm rechnet mit der Formel)
            v = None
        if v is not None:
            return v
    try:
        from step_offenes_rohr import schliessen
        schliessen(solid, t, datei, koerper, netz)
    except Exception:  # Schließen darf die Messung nie verhindern
        t.geschlossen = None
    r = _rohr_mit_ringen(t)
    if r is not None:
        return r
    return _alternative_form(_kantteil(t))


ROHR_MIT_RINGEN_FORMEN = ("Quadratrohr", "Rechteckrohr", "Rundrohr")


def _rohr_mit_ringen(t):
    """Rohr mit langem Ausschnitt, an beiden Enden in der STEP geschlossen (offene_seite.ringe_step): immer das Rohr,
    das Kantteil nur als Auswahl (Patrick 26.10.2026 „ein geschlossenes Rohr ist immer ein Rohr“; STEP 553591,
    17.11.2026: RE 40×15×1,5 mit Schlitz über fast die ganze Länge, 2 mm Rand je Seite, war „Blech gekantet“). Nur mit
    Rohrmaß (ganze Zahlen); sonst None."""
    g = t.geschlossen
    if g is None or t.bauteiltyp != "Blech gekantet":     # Profil (C, U): das Programm wählt das Rohr wie bisher
        return None
    if not (g.offene_seite or {}).get("ringe_step") or g.profilform not in ROHR_MIT_RINGEN_FORMEN or not _rohrmass(g):
        return None
    t.geschlossen, g.alternative = None, t
    g.art_grund = f"Rohr mit Ausschnitt (Enden in der STEP geschlossen, vorher {t.profilform})"
    return g


ROHR_GANZ_TOL = 0.02    # mm: Außenmaß gilt als ganze Zahl (Rohrmaß 30, nicht 30,8)


def _rohrmass(g):
    """Außenmaße eines offen gezeichneten Rohrs sind Rohrmaße: beide ganze Zahlen (Patrick 03.11.2026: 30,8 außen ist
    kein Rohr, sondern ein Kantteil)."""
    return all(abs(v - round(v)) <= ROHR_GANZ_TOL for v in (g.abm_a, g.abm_b))


def _halfenschiene(t, werte):
    """C-Profil mit dicken, schrägen Lippen in den Maßen einer Halfenschiene (normprofile.halfenschiene): Normprofil
    'Halfenschiene 40/22', kein offen gezeichnetes Rechteckrohr (Patrick 03.12.2026). Die ungleiche Wand gehört zur
    Schiene (Lippen dicker als Steg und Flansche): Wandstärke = Steg, sicher."""
    lippe = next((float(m.group(1)) for h in t.hinweise for m in [re.match(r"Abkantung ([0-9.]+) mm", h)] if m), 0.0)
    if lippe <= 0 or not werte:
        return
    n = normprofile.halfenschiene(t.abm_a, t.abm_b, t.abm_a - 2 * lippe, min(werte), max(werte))
    if not n:
        return
    t.normprofil = n
    t.hinweise = [h for h in t.hinweise if not h.startswith("Wandstärke nicht einheitlich")]
    t.hinweise.append(f"{n} erkannt (Ankerschiene, Schlitz {t.abm_a - 2 * lippe:.1f} mm)")
    t.sicherheit["wandstaerke"] = "sicher"


C_SCHLITZ_ROHR = 20.0    # mm: ein C mit Lippen ist nur bis zu diesem Schlitz ein offen gezeichnetes Rohr


def rohr_grund(t):
    """Warum ein offen gezeichnetes Rohr (t.geschlossen) kein Rohr ist (Patrick 03.11.2026), sonst '': krumme
    Außenmaße (30,8), das Rohr wäre größer als das Teil (U 60×40 mit Radien würde RE 60×50), C mit Lippen und
    Schlitz über 20 mm."""
    g = t.geschlossen
    if g is None:
        return "kein Rohr"
    if not _rohrmass(t):
        return "Außenmaß keine ganze Zahl (kein Rohrmaß)"
    if any(abs(x - y) > 0.5 for x, y in zip(sorted((t.abm_a, t.abm_b)), sorted((g.abm_a, g.abm_b)))):
        return f"Rohr wäre größer als das Teil ({g.abm_a:g} × {g.abm_b:g} statt {t.abm_a:g} × {t.abm_b:g})"
    if t.normprofil.startswith(normprofile.HALFEN_NAME):
        return f"{t.normprofil} (Ankerschiene), kein Rohr"
    if t.profilform == "C-Profil" and (g.offene_seite or {}).get("breite", 0) > C_SCHLITZ_ROHR + 1e-6:
        return f"C mit Lippen, Schlitz über {C_SCHLITZ_ROHR:g} mm"
    return ""


VOLUMEN_UEBER_PROFIL = 0.02     # Anteil: so viel mehr Volumen als Querschnitt × Länge heißt Material außerhalb


KANTUNGEN_FORM = {"L-Profil": 1, "U-Profil": 2, "C-Profil": 4}


def _alternative_form(t):
    """Blech gekantet: die Auswahl „Profil“ trägt die Form, die zu den Kantungen passt (Patrick 03.11.2026: ein
    Hutprofil, Z oder Dachwinkel heißt nicht „L-Profil“, sondern offenes Sonderprofil)."""
    b = t.alternative
    k = ((t.blech or {}).get("abwicklung") or {}).get("kantungen") if isinstance(t.blech, dict) else None
    if (t.bauteiltyp == "Blech gekantet" and b is not None and b.bauteiltyp == "Profil" and k
            and (b.profilform in TRAEGER or b.profilform in KANTUNGEN_FORM and KANTUNGEN_FORM[b.profilform] != k)
            and not b.normprofil):
        b.hinweise.append(f"gemessen als {b.profilform}, passt nicht zu {k} Kantungen: offenes Sonderprofil")
        b.profilform = "offenes Sonderprofil"
    return t


def _eine_lange_kantung(abw, laenge):
    """Genau eine Kantung über mindestens die halbe Profillänge, alle anderen kurz (Flanken einer Nase oder eines
    Schlitzes am Ende, die die Abwicklung bei gleicher Dicke als scharfe Kantung sieht; Konturen-Matrix
    30.11.2026: L-Profil mit T-Nase am Ende war „Blech gekantet, mehrachsig, 5 Kantungen“)."""
    lg = [math.dist(*b["punkte"][:2]) for b in abw.get("biegelinien") or () if len(b.get("punkte") or ()) >= 2]
    return bool(laenge) and len([x for x in lg if x >= 0.5 * laenge]) == 1 and \
        all(x >= 0.5 * laenge or x <= 0.1 * laenge for x in lg)


def _kantteil(t):
    """Kantteil mit Biegeradien (außen = innen + Dicke) ohne Standardmaß: Blech gekantet, das L-/U-/C-Profil als
    Auswahl (Patrick 03.11.2026, KANTRADIEN_BLECH). Ein offen gezeichnetes Rohr (t.geschlossen) bleibt wie gemessen,
    wenn rohr_grund nichts findet; ebenso Normprofile und Standard-Kantprofile (t.normprofil). Das Rohr bleibt beim
    Kantteil als Auswahl (b.geschlossen). Umgekehrt wird ein als Blech gekantet gemessenes Teil, dessen Profil ein
    Standard-Kantprofil ist (auch mit größerem Biegeradius), das Profil. Winkel: scharfkantig = L-Profil, mit
    Biegeradien immer Kantteil (normprofile.zuordnen gibt für L kein Kant-L)."""
    b = t.alternative
    if (t.bauteiltyp == "Blech gekantet" and b is not None and b.bauteiltyp == "Profil" and not b.ersatz
            and b.profilform in ("L-Profil", "U-Profil", "C-Profil")):
        if b.profilform == "L-Profil":
            # Winkel (Patrick 03.11.2026): scharfkantig gezeichnet (oder außen scharf, innen Radius) ist ein L-Profil;
            # mit Biegeradius außen = innen + Dicke immer ein Kantteil (auch in Kant-L-Maßen)
            abw = (t.blech or {}).get("abwicklung") or {}
            if abw.get("scharf") and (abw.get("kantungen") == 1 and not abw.get("mehrachsig")
                                      or _eine_lange_kantung(abw, b.laenge)):
                t.alternative, b.alternative = None, t
                return b
            return t
        n = b.normprofil or normprofile.zuordnen(b.profilform, b.abm_a, b.abm_b, b.wandstaerke,
                                                 b.flanschdicke or b.wandstaerke, b.flaeche) or ""
        if n.startswith(normprofile.KANT_REIHEN):
            b.normprofil, t.alternative, b.alternative = n, None, t
            return b
    if not (KANTRADIEN_BLECH and getattr(t, "_kantradien", False) and t.bauteiltyp == "Profil"
            # Flachstahl mit Biegeradien: nur leicht angekantetes Blech (5°, Patrick 05.11.2026, war Dicke 0)
            and t.profilform in ("L-Profil", "U-Profil", "C-Profil", "offenes Sonderprofil", "Flachstahl") + TRAEGER
            # Träger/Sonderprofil mit Biegeradien und gleicher Dicke: Kantteil (C mit Sicke); ein Winkel mit Biegeradien
            # ist immer ein Kantteil, auch in L-Normmaßen (Regel 03.11.2026, A4 Prüfsammlung 07.11.2026: L 30×30×3)
            and (not t.normprofil or t.profilform == "L-Profil")
            and not (t.geschlossen is not None and not rohr_grund(t))
            and b is not None and b.bauteiltyp == "Blech gekantet"):
        return t
    t.alternative = None
    b.alternative = t
    if t.geschlossen is not None:
        b.geschlossen = t.geschlossen
        if t.netz:      # 3D mit offener Seite (Art EO): beim Wechsel auf das Rohr werden Ringe/Wand rot
            b.netz = t.netz
        b.hinweise.append(f"Offenes Rohr als Auswahl: {t.geschlossen.profil_id_vorschlag or t.geschlossen.profilform}"
                          f" – {rohr_grund(t)}")
    return b


def _drehfraes(solid, t, datei, koerper):
    """Dreh- oder Frästeil (step_drehfraes.pruefen): das neue Teil, sonst t (ohne Messung: None). Ein Fehler der
    Prüfung lässt die Messung unverändert."""
    try:
        from step_drehfraes import pruefen
        n = pruefen(solid, t, datei, koerper)
    except Exception:  # Dreh-/Fräs-Erkennung darf die Messung nie verhindern
        return t
    n = n if n is not None and (t is not None or n.drehfraes) else t
    if n is not None and n is t and getattr(t, "sicken", None):
        try:
            _sicken_umrechnen(t)
            _sicken_melden(t)
        except Exception as e_:  # noqa: BLE001 – Meldung der Sicke darf die Messung nie stören: Grund als Hinweis
            t.hinweise.append(f"Sicke erkannt, Meldung nicht möglich ({type(e_).__name__}): Umformen prüfen")
    return n


SICKE_HINWEIS = "nicht gelasert, Umformen als Zusatzarbeit prüfen"
LAENGSSICKE_TIEFE_MIN = 0.2      # mm: flachere Abweichungen der Außenkontur von der Seite sind keine Sicke
LAENGSSICKE_TIEFE_MAX = 0.25    # × kleinere Seite: tiefer ist es kein geprägtes Rohr mehr (z. B. T aus Rohr+Blech)
LAENGSSICKE_ECKE = 3.5           # × Wand: so weit von der Ecke beginnt der gerade Teil einer Seite (Eckradius)
LAENGSSICKE_PROBEN = (0.1, 0.9)  # Anteil der Länge: weitere Querschnitte für „über die ganze Länge“
LAENGSSICKE_WAND = 0.15          # × Wand: Wand an der Sicke höchstens so viel dicker (schräge Flanken) als die Seite


def _laengssicken(s_aussen, x0, y0, x1, y1, wand, s_innen=None):
    """Längssicken (Prägung über die ganze Länge, Geometrie-Katalog D04, Phase 2 H4) eines Quadrat-/Rechteckrohrs:
    Stellen, an denen die Außenkontur im geraden Teil einer Seite mehr als LAENGSSICKE_TIEFE_MIN nach innen springt.
    [dict(seite (0..3: unten, rechts, oben, links im Messsystem), von, bis (Lage längs der Seite [mm], an der
    Oberfläche), breite, tiefe [mm], mitte (x, y) = tiefste Stelle)]."""
    seiten = (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0)))
    ecke = LAENGSSICKE_ECKE * wand
    tief, flach = {i: [] for i in range(4)}, {i: [] for i in range(4)}
    for x, y in {(s_[0], s_[1]) for s_ in s_aussen}:
        ab = (y - y0, x1 - x, y1 - y, x - x0)       # Abstand von jeder Seite nach innen
        i = min(range(4), key=lambda k: ab[k])
        (ax, ay), (bx, by) = seiten[i]
        lg = math.hypot(bx - ax, by - ay)
        lage = ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / lg
        if ab[i] > LAENGSSICKE_TIEFE_MIN:
            if ecke < lage < lg - ecke:
                tief[i].append((lage, ab[i], x, y))
        elif ab[i] <= 0.01:
            flach[i].append(lage)
    out = []
    for i, liste in tief.items():
        liste.sort()
        gruppen = []
        for q in liste:
            if gruppen and q[0] - gruppen[-1][-1][0] <= 2.0:
                gruppen[-1].append(q)
            else:
                gruppen.append([q])
        lg = math.hypot(seiten[i][1][0] - seiten[i][0][0], seiten[i][1][1] - seiten[i][0][1])
        for g in gruppen:
            links = [r for r in flach[i] if r < g[0][0]]
            rechts = [r for r in flach[i] if r > g[-1][0]]
            if not links or not rechts or max(rechts) - min(links) < 0.6 * lg:
                continue        # Seite nicht beiderseits eben (z. B. Anbaublech bestimmt die Hülle): keine Sicke
            von, bis = max(links), min(rechts)
            m = max(g, key=lambda q_: q_[1])
            if bis - von > 0.5 * lg or m[1] > LAENGSSICKE_TIEFE_MAX * min(x1 - x0, y1 - y0):
                continue        # mehr als die halbe Seite oder tiefer als ein Viertel des Rohrs: anderer Querschnitt
            if s_innen and abs(min(_abst_strecke(m[2], m[3], s_) for s_ in s_innen) - wand) > \
                    LAENGSSICKE_WAND * wand + TOL_WAND_GLEICH:
                continue        # Innenwand folgt nicht mit Wandabstand: keine umgeformte Wand (z. B. Anbaublech)
            out.append(dict(seite=i, von=round(von, 2), bis=round(bis, 2), breite=round(bis - von, 2),
                            tiefe=round(m[1], 2), mitte=(m[2], m[3])))
    return out


def _seite_lage(x, y, x0, y0, x1, y1):
    """Nächste Seite (0..3 wie _laengssicken) und Lage längs dieser Seite [mm] eines Punkts im Querschnitt."""
    ab = (y - y0, x1 - x, y1 - y, x - x0)
    i = min(range(4), key=lambda k: ab[k])
    return i, (x - x0, y - y0, x1 - x, y1 - y)[i]


def _laengssicken_melden(t, s_aussen, s_innen, x0, y0, x1, y1, abw, passend=None, schnitt=None):
    """Quadrat-/Rechteckrohr mit Längssicke (Prägung, REF12): das Rohr bleibt Rohr, Schnitt und Schneidweg wie in der
    STEP; je Sicke ein Hinweis (Umformen als Zusatzarbeit, kein Preis, Patrick 16.12.2026 F2). „Über die ganze
    Länge“ nur, wenn die Sicke in jedem Querschnitt aus passend [(z, Schnitt)] an derselben Stelle liegt und diese
    Querschnitte (dazu schnitt(Anteil der Länge) -> (z, Schnitt) bei LAENGSSICKE_PROBEN, nur wenn eine Sicke da ist) mindestens die
    halbe Länge überspannen; sonst nennt der Hinweis, in wie vielen sie gefunden wurde.
    Ist die Wand nur an den schrägen Flanken der Sicke etwas dicker (bis LAENGSSICKE_WAND × Wand) und überall sonst
    gleich, ist das kein Widerspruch der Wandstärke: der Hinweis „Wandstärke nicht einheitlich“ wird zur
    Sicken-Angabe, die Sicherheit „wahrscheinlich“ statt „unsicher“. t.laengssicken = Liste wie _laengssicken plus
    winkel und ganze_laenge."""
    sicken = _laengssicken(s_aussen, x0, y0, x1, y1, t.wandstaerke, s_innen)
    if not sicken:
        return
    weitere = []        # (z, Sicken) je weiterem Querschnitt
    proben = [schnitt(a_) for a_ in LAENGSSICKE_PROBEN] if schnitt else []
    for z, ws in list(passend or ()) + [(z_, ws_) for z_, ws_ in proben if ws_]:
        s_a = _strecken(ws[0][1])
        s_i = [s_ for w in ws[1:] for s_ in _strecken(w[1])]
        weitere.append((z, _laengssicken(s_a, x0, y0, x1, y1, t.wandstaerke, s_i)))
    zs = [z for z, _ in weitere]
    spanne = (max(zs) - min(zs)) if zs else 0.0
    for s_ in sicken:
        s_["winkel"] = round(abw.theta(*s_.pop("mitte")) / 90) % 4 * 90
        treffer = sum(1 for _, liste in weitere if any(
            w["seite"] == s_["seite"] and abs(w["von"] - s_["von"]) <= 0.5 and abs(w["bis"] - s_["bis"]) <= 0.5
            for w in liste))
        s_["ganze_laenge"] = bool(weitere) and treffer == len(weitere) and spanne >= 0.5 * (t.laenge or 0)
        wo = "über die ganze Länge" if s_["ganze_laenge"] else \
            f"in {treffer} von {len(weitere)} Querschnitten (Länge prüfen)" if weitere else "Länge nicht geprüft"
        t.hinweise.append(f"Längssicke (Prägung) an der Seite {s_['winkel']}°: {_mm(s_['breite'])} mm breit, "
                          f"{_mm(s_['tiefe'])} mm tief, {wo}: {SICKE_HINWEIS}")
    t.laengssicken = sicken
    if t.sicherheit.get("wandstaerke") != "unsicher":
        return
    flanke, sonst = [], [t.wandstaerke]
    for m in t.wand_messungen:
        i, lage = _seite_lage(m[1], m[2], x0, y0, x1, y1)
        an_sicke = any(s_["seite"] == i and s_["von"] - 0.5 <= lage <= s_["bis"] + 0.5 for s_ in sicken)
        (flanke if an_sicke else sonst).append(m[3])
    if flanke and max(sonst) - min(sonst) <= TOL_WAND_GLEICH and \
            min(flanke) >= t.wandstaerke - TOL_WAND_GLEICH and max(flanke) <= t.wandstaerke * (1 + LAENGSSICKE_WAND):
        t.sicherheit["wandstaerke"] = "wahrscheinlich"
        t.hinweise = [h if not h.startswith("Wandstärke nicht einheitlich") else
                      f"Wandstärke {_mm(t.wandstaerke)} mm, an den Flanken der Längssicke bis {_mm(max(flanke))} mm"
                      for h in t.hinweise]


class _SickenMerker:
    sicken = None
    _sicke_achse = None


def _sicke_glaetten(solid, sicken, achse):
    """Kopie des Rohrs, in der jede Sicke auf den Rohrquerschnitt zurückgesetzt ist (Wulst außen weg, innen Wand
    gefüllt bzw. umgekehrt beim Einzug): nur für die Profilmessung, damit Länge, Enden und Konturen wie am geraden Rohr
    gemessen werden. Das Original bleibt unverändert."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    o, d = achse
    rd = gp_Dir(*d)
    od = o[0] * d[0] + o[1] * d[1] + o[2] * d[2]
    form = solid
    for s_ in sicken:
        (a, b), (ra, ri) = s_["_band"], s_["_r"]
        h = abs(s_["hoehe"])
        p = gp_Pnt(*(o[k] + d[k] * (a - od) for k in range(3)))
        ax = gp_Ax2(p, rd)

        def ring(r_aus, r_in):
            voll = BRepPrimAPI_MakeCylinder(ax, r_aus, b - a).Shape()
            return BRepAlgoAPI_Cut(voll, BRepPrimAPI_MakeCylinder(ax, r_in, b - a).Shape()).Shape()
        form = BRepAlgoAPI_Cut(form, ring(ra + h + 1.0, ra)).Shape()                 # Wulst außen
        form = BRepAlgoAPI_Cut(form, ring(ri, max(ri - h - 1.0, 0.01))).Shape()       # Einzug innen
        form = BRepAlgoAPI_Fuse(form, ring(ra, ri)).Shape()                          # Wand wie im Rohr
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    u = ShapeUpgrade_UnifySameDomain(form, True, True, True)
    u.Build()
    sol = _liste(u.Shape(), TopAbs_SOLID)
    return sol[0] if len(sol) == 1 else None


def _sicke_messen(solid, datei, koerper, netz):
    """Rundrohr mit Sicke (step_drehfraes.rohr_mit_sicke): Messung am geglätteten Rohr (_sicke_glaetten) mit Hinweis
    je Sicke, oder None (keine Sicke, Messung kein Rundrohr). Ohne diesen Weg trennt die Anbau-Suche den Wulst ab und
    zerteilt dabei das Rohr (Länge nur bis zur Sicke)."""
    try:
        import step_drehfraes as df
        m = _SickenMerker()
        df.drehteil(df.flaechen(solid), m)
        if not m.sicken:
            return None
        glatt = _sicke_glaetten(solid, m.sicken, m._sicke_achse)
        if glatt is None:
            return None
        t = _profil_messen(glatt, datei, koerper, netz)
    except Exception:  # noqa: BLE001 – dann wie bisher (Trennung)
        return None
    if t is None or t.profilform != "Rundrohr":
        return None
    t.sicken, t._sicke_achse = m.sicken, m._sicke_achse
    _sicken_umrechnen(t)
    _sicken_melden(t)
    if t.netz and not t.netz.get("nur_linien"):
        try:
            _sicke_ins_netz(t, solid)
        except Exception as e_:  # noqa: BLE001 – 3D dann ohne Wulst, Messung bleibt: Grund als Hinweis
            t.hinweise.append(f"Sicke in 3D nicht dargestellt ({type(e_).__name__})")
    return t


def _sicken_umrechnen(t):
    """z der Sicken (step_drehfraes.rohr_mit_sicke zählt längs seiner eigenen Zylinderachse) ins System des Teils:
    z ab Ende A längs t.achse_global. Ohne das läge eine außermittige Sicke gespiegelt, wenn die Achsen entgegengesetzt
    zeigen. Braucht _band (Lage längs der Zylinderachse) und t._sicke_achse."""
    achse = getattr(t, "_sicke_achse", None)
    if not achse or not t.ende_a_global or not t.achse_global:
        return
    o, d = achse
    od = sum(o[k] * d[k] for k in range(3))
    for s_ in t.sicken:
        if "_band" not in s_:
            continue
        mitte = (s_["_band"][0] + s_["_band"][1]) / 2
        p = [o[k] + d[k] * (mitte - od) - t.ende_a_global[k] for k in range(3)]
        s_["z"] = round(sum(p[k] * t.achse_global[k] for k in range(3)), 1)


def _sicke_ins_netz(t, solid):
    """3D-Ansicht: die Flächen der Sicke aus der Datei (nicht aus der geglätteten Messform) ins Netz hängen."""
    lok = _transformiere(solid, _rohr_ax3(t))
    zmin = _z_bereich(lok)[0]
    faces = TopTools_IndexedMapOfShape()
    for f in _liste(lok, TopAbs_FACE):
        z0, z1 = _z_bereich(f)
        if any(s_["z"] - s_["breite"] / 2 - 0.5 <= z0 - zmin and z1 - zmin <= s_["z"] + s_["breite"] / 2 + 0.5
               for s_ in t.sicken):
            faces.Add(f)
    if faces.Extent():
        _netz_anhaengen(t.netz, dreiecksnetz(lok, faces, {i: "A" for i in range(1, faces.Extent() + 1)}, [], zmin,
                                             max(t.abm_a, t.abm_b), voll=True))


def _sicken_melden(t):
    """Rohr mit Sicke (step_drehfraes.rohr_mit_sicke, Geometrie-Katalog D04, Plan G4/E2): der Wulst ist umgeformte
    Rohrwand, kein Anbauteil. Die Trennung hat ihn als Anbauteil (Sonstiges) bzw. Restkörper abgelegt: diese Einträge
    fallen weg, auch ihre Positionsmarken-Gravur; dafür je Sicke ein deutlicher Hinweis. Schnitt und Länge bleiben."""
    zonen = [(s_["z"] - s_["breite"] / 2 - 1.0, s_["z"] + s_["breite"] / 2 + 1.0) for s_ in t.sicken]
    weg = [d for d in t.anbauteile if d.get("z") is not None and any(a <= d["z"] <= b for a, b in zonen)]
    for d in weg:
        t.anbauteile.remove(d)
        t.gravur -= d.get("gravur_laenge") or 0.0
        t.gravur_anbau -= d.get("gravur_laenge") or 0.0
        t.gravur_konturen -= 1 if (d.get("gravur_laenge") or 0) > 0 else 0
        t.hinweise = [h for h in t.hinweise if not h.startswith(f"Anbauteil {d['nr']} (")]
    if weg and not t.anbauteile:
        t.sicherheit.pop("anbauteile", None)
        if t.netz:
            (t.netz.get("l") or {}).pop("GA", None)
        t.hinweise = [h for h in t.hinweise if "weitere Restkörper in der Rohrhülle" not in h]
    for s_ in t.sicken:
        art_ = "Wulst" if s_["hoehe"] > 0 else "Einzug"
        if any(h.startswith("Sicke (") and f"z = {s_['z']:g} mm".replace(".", ",") in h for h in t.hinweise):
            continue
        t.hinweise.append(f"Sicke ({art_} {abs(s_['hoehe']):g} mm, {s_['breite']:g} mm breit) bei z = {s_['z']:g} mm: "
                          f"{SICKE_HINWEIS}".replace(".", ","))


def _analysiere(solid, datei="", koerper=1, netz=False, flach_bis=FLACHSTAHL_BIS):
    """Ein Körper: zuerst die Blechprüfung (ebene Bleche, die kein Flachstahl sind, werden als Blech gemessen), sonst
    die Profilmessung. Gekantete Bleche gelten nur dann als Blech, wenn die Profilmessung keinen gleichbleibenden
    Querschnitt findet (ein Kantprofil mit konstantem Querschnitt bleibt L/U/C-Profil)."""
    try:        # Biegerohr (Zylinder + Tori, Plan S9): Mittellinie und gestreckte Länge
        from step_biegerohr import messen as biegerohr_messen
        b = biegerohr_messen(solid, datei, koerper, netz)
    except Exception:  # Biegerohr-Erkennung darf die übrige Messung nie verhindern
        b = None
    if b is not None:
        return b
    try:        # Knickrahmen aus einem Körper (Plan K1-3): in gerade Stücke mit Gehrung teilen, je Stück messen
        from step_knickrahmen import messen as knickrahmen_messen
        b = knickrahmen_messen(solid, datei, koerper, netz)
    except Exception:  # Knickrahmen-Erkennung darf die übrige Messung nie verhindern
        b = None
    if b is not None:
        return b
    p = GProp_GProps()
    BRepGProp.VolumeProperties_s(solid, p)
    volumen = abs(p.Mass())
    try:
        fl = _flach_pruefen(solid, volumen)
    except Exception:  # Blechprüfung darf die Profilmessung nie verhindern
        fl = None
    daten = None
    bsolid = solid
    if fl and fl["art"] == "eben" and fl.get("teilflaechen", 1) > 1:
        # Hauptfläche in mehreren Stücken (angesetzte Stecknasen, Laschen, Boolesche Operationen; Patrick 05.11.2026:
        # Nasen fehlten in der Außenkontur): erst gleiche Ebenen zusammenfassen, dann messen
        from step_abwicklung import _vereinheitlichen
        try:
            s2 = _vereinheitlichen(solid)
            fl2 = _flach_pruefen(s2, volumen)
            if fl2 and fl2["art"] == "eben":
                bsolid, fl = s2, fl2
        except Exception:  # dann wie bisher mit der größten Teilfläche
            pass
    if fl and fl["art"] == "eben":
        daten = _blech_daten(bsolid, fl)
        dicke_ok = fl["dicke"] <= BLECH_DICKE_ANTEIL * daten["breite"] + 1e-6
        # Patrick 03.11.2026: mit „Flache Teile als: Blech“ (flach_bis 0) ist jedes ebene flache Teil ein Blech, auch
        # ein dickes schmales (FL 30 × 8, Platte 50 × 50 × 15); Flachstahl bleibt nur als Auswahl im Prüfdialog, wenn
        # die Größe passt (step.flachstahl_passt). Vierkant (Dicke = Breite) bleibt Vollmaterial.
        if flach_bis <= 0 and not dicke_ok:
            dicke_ok = fl["dicke"] <= BLECH_DICKE_BLECHMODUS * daten["breite"] + 1e-6
        if dicke_ok and not ist_flachstahl(daten["laenge"], daten["breite"], daten["laengsseiten_gerade"], flach_bis):
            b = _blech_teil(solid, datei, koerper, fl, volumen, netz, dict(daten))
            # sehr dünn (Schrift/Markierung als eigener Körper, Patrick 29.10.2026): keine Profilmessung als
            # Flachstahl, die bei Schriftzeichen Hunderte Querschnitte braucht; Ersatzwerte aus den Blechmaßen
            b.alternative = _als_profil(solid, b, "Flachstahl", ersatz=fl["dicke"] <= GRAVUR_DICKE + 1e-6)
            return b
    t = fehler = None
    try:
        t = _profil_messen(solid, datei, koerper, netz)
    except Exception as e:
        fehler = e
    # aufgesetzte Teile (Bolzen, Laschen, Kopfplatten …): nur bei Verdacht trennen und neu messen (sonst bleibt alles
    # wie bisher); Rohrlaser-Geometrie ohne Anbauteile, die Messung ohne Trennung steht kurz in t.trennung und ganz
    # in t.alternative
    verdacht = t is None or not t.profilform or getattr(t, "_anbau_verdacht", False) or \
        t.profilform == "Sonderprofil" or t.sicherheit.get("wandstaerke") == "unsicher"
    if verdacht:
        s_t = _sicke_messen(solid, datei, koerper, netz)
        if s_t is not None:     # Rundrohr mit Sicke (G4): nichts abzutrennen, gemessen ohne den Wulst
            t, fehler, verdacht = s_t, None, False
    if verdacht:
        try:
            g = _getrennt_messen(solid, datei, koerper, netz, t)
        except Exception:  # Trennung gescheitert: Messung ohne Trennung gilt
            g = None
        if g is not None:
            if t is not None and t.profilform:
                t.bauteiltyp = "Profil"
                g.alternative = t       # Messung ohne Trennung: im Prüfdialog wählbar ("ist kein Anbauteil")
            t, fehler = g, None
    if fehler is not None and not (fl and fl["art"] == "gekantet"):
        raise fehler
    if fl and fl["art"] == "gekantet" and "abwicklung" not in fl and t is not None and t.kammern:
        fl["abwicklung"] = dict(fehler="geschlossenes Hohlprofil")     # Rohr, keine Abwicklung rechnen
    if fl and fl["art"] == "gekantet" and "abwicklung" not in fl:
        from step_abwicklung import abwickeln
        try:
            fl["abwicklung"] = abwickeln(solid, fl["dicke"])
        except Exception as e:  # ohne Abwicklung bleibt es bei den Außenmaßen
            fl["abwicklung"] = dict(fehler=str(e))
    mehrachsig = bool(fl and (fl.get("abwicklung") or {}).get("mehrachsig"))
    # geschlossenes Hohlprofil (Rohr) mit sicherer Achse bleibt Rohr: Gehrungen an beiden Enden drücken das Volumen
    # unter Querschnitt × Länge (RE 80x40, 480 mm, 2 × 45°: 83 %), das ist kein ausgeschnittenes Kantteil
    # Patrick 26.10.2026: ein geschlossenes Rohr ist immer ein Rohr, keine Ausnahme (auch wenn die Achse wegen vieler
    # Langlöcher nur "wahrscheinlich" ist oder die Ausschnitte das Volumen drücken)
    rohr = t is not None and bool(t.kammern) and t.profilform not in ("", "offenes Sonderprofil")
    kantteil = rohr and _kein_rohr(solid, t, fl, volumen)
    if kantteil:
        rohr = False
    if fl and fl["art"] == "gekantet" and not rohr and (
            kantteil or t is None or not t.profilform or t.sicherheit.get("achse") != "sicher"
            or t.profilform == "offenes Sonderprofil" or mehrachsig
            or volumen < GEKANTET_ANTEIL * t.flaeche * t.laenge):
        b = _blech_teil(solid, datei, koerper, fl, volumen, netz)
        b.alternative = _als_profil(solid, b, None, t)
        return b
    if t.profilform and not rohr and t.flaeche > 0 and t.laenge > 0 and \
            volumen > (1 + VOLUMEN_UEBER_PROFIL) * t.flaeche * t.laenge:
        # mehr Material als Querschnitt × Länge: Laschen/Kantungen an den Enden (Chassis, Patrick 03.11.2026) – das
        # Teil ist so kein Profil; ohne Abwicklung bleibt es unsicher (nur nach Anhaken übernommen)
        t.sicherheit["profil"] = "unsicher"
        t.hinweise.append(f"Material außerhalb des Profils ({volumen / (t.flaeche * t.laenge) - 1:.0%} mehr als "
                          "Querschnitt × Länge, z. B. gekantete Laschen an den Enden): kein Profil, als Kantteil "
                          "prüfen")
    if t.profilform in ("Vierkantstahl", "Flachstahl") and not rohr:
        # Rohr als Vollkörper gezeichnet (Rohr-Ecken, nur ebene Enden; Supportpaket 10.12.2026): als Quadrat-/
        # Rechteckrohr mit angenommener Wand messen, Vollmaterial bleibt als Auswahl (step_vollrohr)
        try:
            import step_vollrohr
            v = step_vollrohr.messen(solid, t, datei, koerper, netz, _profil_messen)
        except Exception:  # Umrechnung darf die Messung nie verhindern
            v = None
        if v is not None:
            return v
    if t.profilform:
        t.bauteiltyp = "Profil"
        t._kantradien = bool(fl and fl["art"] == "gekantet" and fl.get("biegungen", 0) > 0)
        if fl and t.alternative is None and not rohr and (fl["art"] == "gekantet" or t.profilform == "Flachstahl"):
            try:      # Grenzfall: auch als (gekantetes) Blech messen, im Prüfdialog wählbar
                t.alternative = _blech_teil(solid, datei, koerper, fl, volumen, False, daten and dict(daten))
            except Exception:  # Zweitmessung darf die Messung nie verhindern
                t.alternative = None
    return t


def _kein_rohr(solid, t, fl, volumen):
    """Geschlossen gemessenes Sonderprofil ohne sicheres Profil und Wandstärke (Wand 1 bis 22 mm), das sich als
    Kantteil abwickeln lässt und dessen Zuschnitt × Dicke das Volumen trifft: ein gekantetes Blech (C-Halter mit
    eingerollten Enden, Patrick 05.11.2026), kein Rohr. Die Abwicklung bleibt in fl."""
    if not (fl and fl["art"] == "gekantet" and t.profilform == "Sonderprofil"
            and t.sicherheit.get("profil") == "unsicher" and t.sicherheit.get("wandstaerke") == "unsicher"):
        return False
    from step_abwicklung import abwickeln
    try:
        abw = abwickeln(solid, fl["dicke"])
    except Exception:  # ohne Abwicklung bleibt es beim Rohr
        return False
    a = (abw or {}).get("flaeche_netto")
    if abw.get("fehler") or not a or abs(a * fl["dicke"] - volumen) > 0.05 * volumen:
        return False
    fl["abwicklung"] = abw
    return True


def _als_profil(solid, b, form=None, t=None, ersatz=False):
    """Ein als Blech gemessenes Teil als Profil (Flachstahl bzw. L-/U-/C-Profil): die Profilmessung, wenn sie diese
    Form liefert, sonst Ersatzwerte aus den Blechmaßen (Länge × Breite) mit Prüfstatus 'prüfen'."""
    if t is None and not ersatz:
        try:
            t = _profil_messen(solid, b.datei, b.koerper, False)
        except Exception:  # nicht als Profil messbar: Ersatzwerte
            t = None
    passt = t is not None and t.laenge > 0 and (t.profilform == form if form else
                                                t.profilform in ("L-Profil", "U-Profil", "C-Profil"))
    if passt:
        t.bauteiltyp = "Profil"
        if not form:
            t.hinweise.append("als Profil gemessen, Volumen kleiner als Querschnitt × Länge (Ausschnitte?) – prüfen")
        return t
    bl = b.blech
    d = bl["dicke"]
    e = Teil(datei=b.datei, koerper=b.koerper, bauteiltyp="Profil", ersatz=True, laenge=bl["laenge"], konturen=2)
    if form == "Flachstahl":
        e.profilform, e.abm_a, e.abm_b, e.wandstaerke = "Flachstahl", bl["breite"], d, d
        e.flaeche = bl["breite"] * d
        e.ende_a = e.ende_b = e.ende_a_huelle = e.ende_b_huelle = bl["breite"]
        e.innen, e.innen_konturen = bl.get("umfang_innen", 0.0), bl.get("innen", 0)
        e.bohrungen, e.innen_liste = dict(bl.get("bohrungen") or {}), list(bl.get("innen_liste") or [])
        e.konturen += e.innen_konturen
    else:
        e.profilform, e.abm_a, e.abm_b, e.wandstaerke = "L-Profil", bl["breite"], bl.get("hoehe", 0.0), d
        e.flaeche = bl["volumen"] / bl["laenge"] if bl["laenge"] else 0.0
        e.ende_a = e.ende_b = e.ende_a_huelle = e.ende_b_huelle = bl["breite"] + bl.get("hoehe", 0.0)
    e.ende_a_gerade = e.ende_b_gerade = True
    e.schneidweg = e.ende_a + e.ende_b + e.innen
    e.achse_global, e.ende_a_global, e.x_global = b.achse_global, b.ende_a_global, b.x_global
    e.sicherheit.update(profil="unsicher", laenge="wahrscheinlich", wandstaerke="sicher", konturen="unsicher")
    e.hinweise.append(f"Ersatzwerte aus der Blechmessung ({form or 'L-Profil'} aus Länge × Breite), Schnitte "
                      "und Profil prüfen")
    return e


# ------------------------------------------------------------------ Anbauteile
# Aufgeschweißte Bolzen, Laschen, Bleche, Muttern oder Kopfplatten, die der Kunde zusammen mit dem Rohr als EINEN Körper
# konstruiert hat, oder als eigenen Körper, der das Rohr berührt (Plan "STEP-Import Anbauteile", Patrick 22.10.2026).
# Grundidee: Bearbeitungen (Bohrungen, Schlitze, Gehrungen, Gravuren) nehmen Material weg und liegen in der Rohrhülle,
# Anbauteile ergänzen Material außerhalb. Rohrhülle = Prisma aus der Außenkontur des häufigsten Querschnitts über den
# Bereich der Wandflächen. Körper ∩ Hülle = Rohrlaser-Geometrie (bisherige Messung), Körper − Hülle = Anbauteile.
# Unter einem Anbauteil bleibt die Rohrwand in der Schnittmenge geschlossen: keine künstlichen Konturen.
FUZZY = 1e-3                 # mm, Toleranz der Booleschen Operationen (die Hülle liegt genau auf dem Außenmantel)


# Rechenkern 2.0 (Master-Auftrag 24.11.2026): Boolesche Operationen rechnen die Schnitte der Flächenpaare auf allen
# Kernen (OpenCascade-Parallelmodus wie schon _schnitt). Offene U-Profile verbringen ~60 % der Messung hier; K08
# 21,6 → 16,5 s, eine Baugruppe mit 48 Körpern in 3 Messprozessen 50,7 → 43,8 s. Das Ergebnis ist dasselbe (alle
# 126 Test-STEPs bitgleich, step_benchmark vergleich). RL_BOOLESCH_SEQ=1 schaltet es zur Fehlersuche ab.
BOOLESCH_PARALLEL = not os.environ.get("RL_BOOLESCH_SEQ")


def boolesch(art, a, b, fuzzy=FUZZY):
    """Boolesche Operation a ∩ b ("und"), a ∪ b ("plus") bzw. a − b ("minus") mit Toleranz fuzzy, GENAU EINMAL
    gerechnet (gebaut, IsDone() prüfen). Tempo 21.11.2026: BRepAlgoAPI_Fuse(a, b) rechnet schon im Konstruktor (ohne
    Toleranz); ein SetFuzzyValue + Build() danach rechnete alles ein zweites Mal. Maße, Konturen und Schnittlängen wie
    zuvor (126 Test-STEPs); bei offen gezeichneten U-Profilen liegen nur die Stützpunkte der Konturlinien der Variante
    „aus dem Rohr“ etwas anders auf derselben Kontur (≤ 0,04 mm)."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    try:  # OCP >= 7.8
        from OCP.collections import List_TopoDS_Shape as TopTools_ListOfShape
    except ImportError:
        from OCP.TopTools import TopTools_ListOfShape
    op = {"und": BRepAlgoAPI_Common, "plus": BRepAlgoAPI_Fuse, "minus": BRepAlgoAPI_Cut}[art]()
    args, tools = TopTools_ListOfShape(), TopTools_ListOfShape()
    args.Append(a)
    tools.Append(b)
    op.SetArguments(args)
    op.SetTools(tools)
    if fuzzy:
        op.SetFuzzyValue(fuzzy)
    if BOOLESCH_PARALLEL:
        op.SetRunParallel(True)
    uhr = time.perf_counter()
    op.Build()
    _zaehlen("boolesch", time.perf_counter() - uhr)
    return op
ANBAU_DICKE_MIN = 0.05       # mm, mittlere Dicke 2·V/A darunter: Rechenrest der Booleschen Operation, kein Teil
ANBAU_KONTAKT = 0.05         # mm, ein eigener Körper gilt als aufgesetzt, wenn er das Rohr so nah berührt
REGEL_MIN = 0.4              # Anteil der Schnitte im Regelquerschnitt, ab dem getrennt wird
REGEL_SICHER = 0.6           # darunter: Trennung unsicher (Prüfstatus prüfen)
MARKE_KREUZ = 10.0           # mm, Strichlänge der Positionsmarke (Kreuz aus zwei Strichen)
# Vorgabe-Bearbeitung je Art (Patrick 22.10.2026, Frage F1 a); im Programm je Anbauteil änderbar
ANBAU_BEARBEITUNG = {"Bolzen": "Positionsmarke", "Mutter": "Umriss", "Lasche": "Umriss", "Blech": "Umriss",
                     "Kopfplatte": "keine", "Sonstiges": "Umriss"}


def virtuell_ablegen(form, koerper):
    """Virtuelles Bauteil (so wird gelasert: Teil ∪ Stege bzw. Ringe, in Dateilage) als STEP in den Ordner VIRTUELL
    schreiben, Datei k<Körper>.step (Patrick 26.10.2026: STEP-Export für die Maschine). Ohne Ordner nichts; ein Fehler
    beim Schreiben ändert die Messung nicht."""
    if not VIRTUELL or form is None:
        return
    try:
        from pathlib import Path

        from step_schreiben import form_schreiben
        Path(VIRTUELL).mkdir(parents=True, exist_ok=True)
        form_schreiben(form, Path(VIRTUELL) / f"k{int(koerper or 1)}.step", f"Teil {int(koerper or 1)} virtuell")
    except Exception:  # noqa: BLE001 – die Messung bleibt gültig
        pass


def _volumen_rechnen(shape):
    p = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, p)
    return abs(p.Mass())


def _volumen(shape):
    return _gemerkt("V", shape, _volumen_rechnen)


def _flaechen_punkte(face):
    """Eckpunkte und je Kante drei Punkte einer Fläche (wie die Wandflächenprüfung in _profil_messen)."""
    pts = [BRep_Tool.Pnt_s(TopoDS.Vertex(v)) for v in _liste(face, TopAbs_VERTEX)]
    for e in _liste(face, TopAbs_EDGE):
        c = BRepAdaptor_Curve(TopoDS.Edge(e))
        for u in (0.25, 0.5, 0.75):
            pts.append(c.Value(c.FirstParameter() + u * (c.LastParameter() - c.FirstParameter())))
    return pts


def _boolesch(art, a, b):
    """Schnittmenge ('common') bzw. Differenz ('cut') mit Fuzzy-Toleranz; None, wenn OpenCascade scheitert."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut
    try:  # OCP >= 7.8
        from OCP.collections import List_TopoDS_Shape as Liste
    except ImportError:
        from OCP.TopTools import TopTools_ListOfShape as Liste
    op = (BRepAlgoAPI_Common if art == "common" else BRepAlgoAPI_Cut)()
    la, lb = Liste(), Liste()
    la.Append(a)
    lb.Append(b)
    op.SetArguments(la)
    op.SetTools(lb)
    op.SetFuzzyValue(FUZZY)
    uhr = time.perf_counter()
    op.Build()
    _zaehlen("boolesch", time.perf_counter() - uhr)
    return op.Shape() if op.IsDone() else None


def _hohl_regel(lok, zmin, zmax, n=25):
    """Häufigster Hohlquerschnitt (zwei Konturen, innen liegend) an n Stellen. Bohrungen machen einzelne Schnitte
    kleiner, Anbauteile größer: die Mehrheit ist das Rohr (bei Gleichstand die kleinere Außenkontur).
    Ergebnis (Anteil der Schnitte, Konturen, z) oder (0, None, None)."""
    gruppen = []
    for i in range(n):
        z = zmin + (i + 0.537) / (n + 0.1) * (zmax - zmin)
        ws = _schnitt(lok, z)
        if len(ws) != 2 or not _innen_liegend(ws[1][1], ws[0][1]):
            continue
        s = (ws[0][0] - ws[1][0], ws[0][0], ws, z)
        for g in gruppen:
            if abs(g[0][0] - s[0]) <= 0.002 * g[0][0] and abs(g[0][1] - s[1]) <= 0.002 * g[0][1]:
                g.append(s)
                break
        else:
            gruppen.append([s])
    if not gruppen:
        return 0.0, None, None
    g = max(gruppen, key=lambda g: (len(g), -g[0][1]))
    mitte = min(g, key=lambda s: abs(s[3] - (zmin + zmax) / 2))
    return len(g) / n, mitte[2], mitte[3]


def _huellflaeche(strecken):
    """Fläche der konvexen Hülle eines Polygonzugs."""
    pts = sorted({(round(x, 6), round(y, 6)) for st in strecken for x, y in ((st[0], st[1]), (st[2], st[3]))})
    if len(pts) < 3:
        return 0.0

    def kreuz(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    unten, oben = [], []
    for p in pts:
        while len(unten) >= 2 and kreuz(unten[-2], unten[-1], p) <= 0:
            unten.pop()
        unten.append(p)
    for p in reversed(pts):
        while len(oben) >= 2 and kreuz(oben[-2], oben[-1], p) <= 0:
            oben.pop()
        oben.append(p)
    h = unten[:-1] + oben[:-1]
    return abs(sum(h[i][0] * h[(i + 1) % len(h)][1] - h[(i + 1) % len(h)][0] * h[i][1] for i in range(len(h)))) / 2


def _nur_kreis_strecke(draht):
    """True, wenn der Draht nur aus Strecken und Kreis(bögen) besteht."""
    from OCP.GeomAbs import GeomAbs_Circle
    ex = TopExp_Explorer(draht, TopAbs_EDGE)
    while ex.More():
        if BRepAdaptor_Curve(TopoDS.Edge(ex.Current())).GetType() not in (GeomAbs_Line, GeomAbs_Circle):
            return False
        ex.Next()
    return True


def _laengsanbau_kontur(aussen, innen, wand):
    """Anbau über (fast) die ganze Länge: Außenkontur des Rohrs als Innenkontur + Wandstärke, wenn das eine Grundform
    (Kreis/Rechteck) ergibt und in der gemessenen Außenkontur liegt. Sonst None (Sonderprofil bleibt Sonderprofil)."""
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffset
    from OCP.GeomAbs import GeomAbs_Intersection
    if wand <= 0:
        return None
    # BRepOffsetAPI_MakeOffset stürzt bei Ellipsen/Freiformkanten ab (Anhänger-Dach aus Patricks STEP, 05.11.2026:
    # Kreis als Ellipse mit gleichen Radien): Kanten als Kreis/Strecke, sonst kein Längsanbau-Kandidat
    innen = _draht_analytisch(innen, 1e-4) or innen
    if not _nur_kreis_strecke(innen):
        return None
    ab = Bnd_Box()
    BRepBndLib.AddOptimal_s(aussen, ab, False, False)
    best = None
    for vz in (1, -1):
        try:
            mo = BRepOffsetAPI_MakeOffset(innen, GeomAbs_Intersection)
            mo.Perform(vz * wand)
            if not mo.IsDone():
                continue
            for w in _liste(mo.Shape(), TopAbs_WIRE):
                mf = BRepBuilderAPI_MakeFace(TopoDS.Wire(w), True)
                if mf.IsDone() and (best is None or _flaeche(mf.Face()) > best[0]):
                    best = (_flaeche(mf.Face()), TopoDS.Wire(w))
        except Exception:  # Versatz nicht möglich: kein Längsanbau-Kandidat
            continue
    if best is None:
        return None
    w = best[1]
    wb = Bnd_Box()
    BRepBndLib.AddOptimal_s(w, wb, False, False)
    if any(wb.CornerMin().Coord(i) < ab.CornerMin().Coord(i) - 0.05 or
           wb.CornerMax().Coord(i) > ab.CornerMax().Coord(i) + 0.05 for i in (1, 2)):
        return None
    if not _profilform(w, wb.CornerMax().X() - wb.CornerMin().X(), wb.CornerMax().Y() - wb.CornerMin().Y()):
        return None
    return w


def _anbau_trennen(solid):
    """Trennt Anbauteile von einem Hohlprofil (ein Körper). Ergebnis None (kein Hohlprofil, nichts abzutrennen oder
    unplausibel) oder dict(rohr=Solid, anbau=[Solid], regelanteil, laengsanbau, rest) – alles in Dateilage, das
    Original bleibt unverändert. Achse: wie die Messung; trägt der häufigste Querschnitt weniger als die Hälfte der
    Schnitte, werden die beiden anderen Hauptrichtungen der Flächennormalen als Achse versucht."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    achsen, mitte = _achse_grob(solid, alle=True)
    best = None
    for nr, achse in enumerate(achsen):
        ax3, _ = _lage(solid, (achse, mitte))
        lok = _transformiere(solid, ax3)
        zmin, zmax = _z_bereich(lok)
        anteil, ws, z = _hohl_regel(lok, zmin, zmax)
        if ws and (best is None or anteil > best[0]):
            best = (anteil, ws, z, ax3, lok)
        if best is None and nr == 0 or best and best[0] >= 0.5:
            break          # kein Hohlprofil (Blech, offenes Profil) oder Achse eindeutig
    if best is None or best[0] < REGEL_MIN:
        return None
    anteil, ws, z, ax3, lok = best
    aussen, innen = ws[0][1], ws[1][1]
    s_a, s_i = _strecken(aussen), _strecken(innen)
    ab = Bnd_Box()
    BRepBndLib.AddOptimal_s(aussen, ab, False, False)
    laengs = False
    form = _profilform(aussen, ab.CornerMax().X() - ab.CornerMin().X(), ab.CornerMax().Y() - ab.CornerMin().Y())
    # Rohre sind außen konvex; eine eingebuchtete Außenkontur (z. B. Blech längs auf dem Rohr) oder keine Grundform:
    # Rohrkontur aus Innenkontur + Wandstärke versuchen
    if not form or ws[0][0] < 0.98 * _huellflaeche(s_a):
        kand = _laengsanbau_kontur(aussen, innen, _wandstaerke(aussen, innen, s_a, s_i, z))
        if kand is not None:
            aussen, s_a, laengs = kand, _strecken(kand), True
        elif not form:
            return None
    # Wandbereich entlang der Achse: Flächen auf der Außen- oder Innenkontur (nicht der Hüllquader des Körpers – eine
    # Kopfplatte jenseits des Endes gehört nicht zur Rohrlänge)
    z0 = z1 = None
    for f in _liste(lok, TopAbs_FACE):
        pts = _flaechen_punkte(f)
        if all(_nah_zug(p.X(), p.Y(), s_a, TOL_WAND) for p in pts) or \
                all(_nah_zug(p.X(), p.Y(), s_i, TOL_WAND) for p in pts):
            b = Bnd_Box()
            BRepBndLib.AddOptimal_s(f, b, False, False)
            z0 = b.CornerMin().Z() if z0 is None else min(z0, b.CornerMin().Z())
            z1 = b.CornerMax().Z() if z1 is None else max(z1, b.CornerMax().Z())
    if z0 is None or z1 - z0 < 1.0:
        return None
    tr = gp_Trsf()
    tr.SetTranslation(gp_Vec(0, 0, z0 - z))
    mf = BRepBuilderAPI_MakeFace(TopoDS.Wire(BRepBuilderAPI_Transform(aussen, tr, True).Shape()), True)
    if not mf.IsDone():
        return None
    huelle = BRepPrimAPI_MakePrism(mf.Face(), gp_Vec(0, 0, z1 - z0)).Shape()
    weg = _boolesch("cut", lok, huelle)
    if weg is None:
        return None
    anbau = [TopoDS.Solid(x) for x in _liste(weg, TopAbs_SOLID)
             if 2 * _volumen(x) / max(_flaeche(x), 1e-9) >= ANBAU_DICKE_MIN]
    if not anbau:
        return None
    rohr = _boolesch("common", lok, huelle)
    teile = sorted(_liste(rohr, TopAbs_SOLID), key=_volumen, reverse=True) if rohr is not None else []
    anteil_anbau = sum(_volumen(a) for a in anbau) / _volumen(teile[0]) if teile else 0.0
    if not teile or anteil_anbau > 3:
        return None        # weit mehr Anbau als Rohr: so nicht plausibel, Teil wie bisher messen
    inv = gp_Trsf()
    inv.SetTransformation(ax3)
    inv.Invert()

    def zurueck(s):
        return TopoDS.Solid(BRepBuilderAPI_Transform(s, inv, True).Shape())
    return dict(rohr=zurueck(teile[0]), anbau=[zurueck(a) for a in anbau], regelanteil=anteil, laengsanbau=laengs,
                rest=len(teile) - 1, mehr_anbau=anteil_anbau > 1)


def _flach_dicke(lok):
    """Dicke, wenn der Körper eine Platte ist: die größte ebene Fläche mal dem Abstand zur parallelen Gegenfläche
    ergibt das Volumen (±10 %) und die Dicke ist klein gegen die Fläche; sonst None."""
    vol = _volumen(lok)
    best = None
    for _, ebenen in _ebenen_gruppen(lok):
        groesste = max(ebenen, key=lambda e: e[1])
        for e in ebenen:
            d = abs(e[0] - groesste[0])
            if d > 0.05 and (best is None or groesste[1] > best[0]):
                best = (groesste[1], d)
    if best is None:
        return None
    flaeche, d = best
    return d if abs(flaeche * d - vol) <= 0.1 * vol and d <= math.sqrt(flaeche) / 2 else None


def _aufstand_huelle(r, lok, s_a, lg):
    """Aufstandsflächen eines Körpers, dessen anliegende Flächen über das Rohr hinausragen: Flächen mit Punkten auf
    der Außenkontur, geschnitten mit der Rohrhülle (Prisma aus der Außenkontur über die Länge, im System ab Ende A)."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    if "huelle" not in r:
        mf = BRepBuilderAPI_MakeFace(r["aussen"], True)
        r["huelle"] = BRepPrimAPI_MakePrism(mf.Face(), gp_Vec(0, 0, lg)).Shape() if mf.IsDone() else None
    if r["huelle"] is None:
        return []
    out = []
    for f in _liste(lok, TopAbs_FACE):
        if not any(_nah_zug(p.X(), p.Y(), s_a, TOL_WAND) for p in _flaechen_punkte(f)):
            continue
        teil = _boolesch("common", f, r["huelle"])
        if teil is None:
            continue
        out += [g for g in _liste(teil, TopAbs_FACE) if _flaeche(g) > 0.01 and
                all(_nah_zug(p.X(), p.Y(), s_a, TOL_WAND) for p in _flaechen_punkte(g))]
    return out


def _rohr_ax3(t):
    """System des Rohrs: Ursprung Ende A auf der Schwerlinie, Z = Achse, X = Breite (wie das Netz der 3D-Ansicht)."""
    return gp_Ax3(gp_Pnt(*t.ende_a_global), gp_Dir(*t.achse_global), gp_Dir(*t.x_global))


def _linienzug(kante, schritt=1.0):
    c = BRepAdaptor_Curve(TopoDS.Edge(kante))
    u0, u1 = c.FirstParameter(), c.LastParameter()
    n = max(2, min(120, int(_kantenlaenge(kante) / schritt) + 1))
    zug = []
    for k in range(n + 1):
        q = c.Value(u0 + (u1 - u0) * k / n)
        zug += [round(q.X(), 2), round(q.Y(), 2), round(q.Z(), 2)]
    return zug


def _netz_anhaengen(netz, dazu):
    basis = len(netz["p"]) // 3
    netz["p"] += dazu["p"]
    if "fk" in netz:            # Flächenkatalog: Nummern hinter die des Netzes; ohne Katalog (ergänzte Wand, Ringe)
        k0 = len(netz["fk"])    # ein Eintrag „Netz“ = nur am Netz messbar
        if "fk" in dazu:
            netz["fk"] += dazu["fk"]
            for art_, nrn in (dazu.get("tf") or {}).items():
                netz.setdefault("tf", {}).setdefault(art_, []).extend(k0 + n for n in nrn)
        else:
            netz["fk"].append(dict(a="Netz"))
            for art_, idx in dazu["t"].items():
                netz.setdefault("tf", {}).setdefault(art_, []).extend([k0] * (len(idx) // 3))
    for art_, idx in dazu["t"].items():
        netz["t"].setdefault(art_, []).extend(basis + i for i in idx)
    for art_, zuege in dazu["l"].items():
        netz["l"].setdefault(art_, []).extend(zuege)


def _anbau_beschreiben(t, teile, quelle, netz=False, mit_flaechen=True):
    """Je Anbauteil (Solid in Dateilage) einen Eintrag in t.anbauteile: Art, Lage am Rohr (z ab Ende A, Winkel und
    Seite wie Bohrungen, siehe _Abwicklung), Aufstandsfläche, Höhe, Volumen, Vorgabe-Bearbeitung und Gravurlänge,
    Vertrauen. Die Gravur geht in t.gravur (nie in den Schneidweg). mit_flaechen: das Anbauteil ins Netz (Art AN);
    eigene Körper der Baugruppe haben ein eigenes Netz, dort nur die Gravurlinien (GA)."""
    r = t._rahmen
    abw, s_a, lg = r["abw"], r["s_aussen"], t.laenge
    ax3 = _rohr_ax3(t)
    tol = 0.01
    for teil in teile:
        lok = _transformiere(teil, ax3)
        za, zb = _z_bereich(lok)
        alle_pkt = [p for f in _liste(lok, TopAbs_FACE) for p in _flaechen_punkte(f)]
        d = dict(nr=len(t.anbauteile) + 1, art="Sonstiges", quelle=quelle, z=None, winkel=None, u=None, seite=None,
                 aufstand=None, hoehe=None, volumen=round(_volumen(lok), 1), bearbeitung=None, gravur_laenge=0.0,
                 vertrauen="sicher", hinweis="")
        rand, gravur_linien = [], []
        if zb <= tol or za >= lg - tol:
            # jenseits eines Endes: Kopf- bzw. Fußplatte, kein Eingriff in die Rohrwand
            ende = "A" if zb <= tol else "B"
            d.update(art="Kopfplatte", z=0.0 if ende == "A" else round(lg, 2), seite=f"Ende {ende}",
                     hoehe=round(-za if ende == "A" else zb - lg, 2))
        else:
            auf = [f for f in _liste(lok, TopAbs_FACE)
                   if all(_nah_zug(p.X(), p.Y(), s_a, TOL_WAND) and -tol <= p.Z() <= lg + tol
                          for p in _flaechen_punkte(f))]
            from OCP.BRepTools import BRepTools
            karte, zahl, loch = TopTools_IndexedMapOfShape(), {}, False
            for f in auf:
                loch |= len(_liste(f, TopAbs_WIRE)) > 1
                for e in _liste(BRepTools.OuterWire_s(TopoDS.Face(f)), TopAbs_EDGE):
                    i = karte.Add(e)
                    zahl[i] = zahl.get(i, 0) + 1
            if not auf:     # Fläche größer als die Auflage (Blech steht über): Teil der Fläche auf der Rohrhülle
                auf = _aufstand_huelle(r, lok, s_a, lg)
                for f in auf:
                    loch |= len(_liste(f, TopAbs_WIRE)) > 1
                    for e in _liste(BRepTools.OuterWire_s(TopoDS.Face(f)), TopAbs_EDGE):
                        i = karte.Add(e)
                        zahl[i] = zahl.get(i, 0) + 1
            rand = [karte.FindKey(i) for i, n in zahl.items() if n == 1]
            if rand:
                pts = _punkte_kanten(rand)
            else:   # nur Linien- oder Punktberührung (eigener Körper): Punkte nahe am Mantel
                pts = [p for p in alle_pkt if _nah_zug(p.X(), p.Y(), s_a, 0.1) and -tol <= p.Z() <= lg + tol]
                d["vertrauen"] = "prüfen"
                d["hinweis"] = "keine Aufstandsfläche, nur Berührung"
            if not pts:
                continue
            uv = [(abw.u(p.X(), p.Y()), p.Z()) for p in pts]
            uv = _u_entrollen(uv, abw.umfang)      # über die 0°-Naht fortlaufend
            form, (uc, vc), _ = _form_2d(uv) if len(uv) >= 3 else (("Punkt", 0.0, 0.0), uv[0], 0.0)
            winkel, px, py = abw.punkt(uc)
            if r["kasten"]:
                # Seite je Punkt über die Wand, auf der er liegt (Mitte dieser Wand gibt den Winkel)
                seiten, ecke = set(), False
                for p in pts:
                    dx, dy = p.X() - abw.cx, p.Y() - abw.cy
                    auf_x, auf_y = abs(abs(dx) - r["hx"]) < 0.05, abs(abs(dy) - r["hy"]) < 0.05
                    if auf_x and auf_y:
                        continue                       # genau auf einer Kante: zählt zu beiden Seiten
                    if not (auf_x or auf_y):
                        ecke = True                    # in der Eckrundung
                    elif auf_x:
                        seiten.add(round(abw.theta(abw.cx + math.copysign(r["hx"], dx), abw.cy) / 90) % 4)
                    else:
                        seiten.add(round(abw.theta(abw.cx, abw.cy + math.copysign(r["hy"], dy)) / 90) % 4)
                d["seite"] = f"{seiten.pop() * 90}°" if len(seiten) == 1 and not ecke else "Ecke"
            u = uc % abw.umfang
            umfang = sum(_kantenlaenge(e) for e in rand)
            aufstand = dict(form=form[0], umfang=round(umfang, 2), flaeche=round(sum(_flaeche(f) for f in auf), 2))
            if form[0] == "Kreis":
                aufstand["durchmesser"] = round(form[1], 2)
            else:
                aufstand.update(laenge=round(form[1], 2), breite=round(form[2], 2))
            aussen_pkt = [p for p in alle_pkt if not _im_material(p.X(), p.Y() + 1.37e-6, s_a)]
            d.update(z=round(vc, 2), winkel=round(winkel % 360, 1) % 360,
                     u=round(0.0 if abw.umfang - u < 0.005 else u, 2), aufstand=aufstand,
                     hoehe=round(_max_abstand_zug([(p.X(), p.Y()) for p in aussen_pkt], s_a), 2))
            dicke = _flach_dicke(lok)
            if rand and form[0] == "Kreis" and (loch or d["hoehe"] >= 0.5 * form[1]):
                d["art"] = "Mutter" if loch else "Bolzen"      # flache runde Scheibe: Blech (Ronde)
            elif rand and loch and dicke is None:
                d["art"] = "Mutter"
            elif dicke is not None and rand:
                breite = form[1] if form[0] == "Kreis" else min(form[1:])
                d["art"] = "Lasche" if abs(breite - dicke) <= max(0.2, 0.2 * dicke) else "Blech"
            # Positionsmarke: Kreuz in der Mitte, ein Strich längs, einer quer (Sehne auf der Wand)
            (_, ax_, ay_), (_, bx_, by_) = abw.punkt(uc - 0.5), abw.punkt(uc + 0.5)
            tl = math.hypot(bx_ - ax_, by_ - ay_) or 1.0
            tx, ty, h = (bx_ - ax_) / tl, (by_ - ay_) / tl, MARKE_KREUZ / 2
            gravur_linien = [[round(v, 2) for v in (px, py, vc - h, px, py, vc + h)],
                             [round(v, 2) for v in (px - h * tx, py - h * ty, vc, px + h * tx, py + h * ty, vc)]]
            # Lage der Gravur fürs 3D aus den Eingaben und den STEP-Export (Mitte, Richtung quer, Normale nach außen)
            nx_, ny_ = ty, -tx
            if nx_ * (px - abw.cx) + ny_ * (py - abw.cy) < 0:
                nx_, ny_ = -nx_, -ny_
            d["marke"] = dict(m=[round(px, 3), round(py, 3), round(vc, 3)], t=[round(tx, 6), round(ty, 6)],
                              n=[round(nx_, 6), round(ny_, 6)], c=[round(abw.cx, 3), round(abw.cy, 3)],
                              rund=t.profilform == "Rundrohr")
            if rand:
                d["umriss_linien"] = [_linienzug(e) for e in rand]
        art_ = d["art"]
        if art_ == "Sonstiges" or d["seite"] == "Ecke" or (t.trennung or {}).get("laengsanbau"):
            d["vertrauen"] = "prüfen"
        bearbeitung = ANBAU_BEARBEITUNG[art_]
        if bearbeitung == "Umriss" and not rand:
            bearbeitung = "Positionsmarke"
        d["bearbeitung"] = bearbeitung
        d["gravur_laenge"] = round(sum(_kantenlaenge(e) for e in rand), 2) if bearbeitung == "Umriss" else \
            2 * MARKE_KREUZ if bearbeitung == "Positionsmarke" else 0.0
        if d["vertrauen"] != "sicher":
            t.hinweise.append(f"Anbauteil {d['nr']} ({art_}) bei z = {d['z'] or 0:.0f} mm nicht sicher erkannt, prüfen")
            t.sicherheit["anbauteile"] = "unsicher"
        t.sicherheit.setdefault("anbauteile", "sicher")
        t.gravur += d["gravur_laenge"]
        t.gravur_anbau += d["gravur_laenge"]
        t.gravur_konturen += 1 if d["gravur_laenge"] > 0 else 0
        t.anbauteile.append(d)
        if netz and t.netz is not None:
            dazu = dict(p=[], t={}, l={})
            if mit_flaechen:
                faces = TopTools_IndexedMapOfShape()
                TopExp.MapShapes_s(lok, TopAbs_FACE, faces)
                dazu = dreiecksnetz(lok, faces, {i: "AN" for i in range(1, faces.Extent() + 1)}, [], 0.0,
                                    max(t.abm_a, t.abm_b))
            if bearbeitung == "Umriss":
                dazu["l"]["GA"] = [_linienzug(e) for e in rand]
            elif bearbeitung == "Positionsmarke":
                dazu["l"]["GA"] = gravur_linien
            _netz_anhaengen(t.netz, dazu)


def _getrennt_messen(solid, datei, koerper, netz, ohne=None):
    """Messung mit abgetrennten Anbauteilen oder None (nichts abzutrennen). Die Profilmessung läuft unverändert auf
    der Rohrlaser-Geometrie; 'trennung' enthält Regelanteil, Längsanbau und die Messung ohne Trennung (ohne, kurz)."""
    tr = _anbau_trennen(solid)
    if tr is None:
        return None
    t = _profil_messen(tr["rohr"], datei, koerper, netz)
    if not t.profilform or getattr(t, "_rahmen", None) is None:
        return None
    t = _umgeformte_enden(t, tr, datei, koerper, netz)
    o = ohne
    ohne = dict(profil_id=o.profil_id_vorschlag or o.profilform or None, laenge=round(o.laenge, 2),
                schneidweg=round(o.schneidweg, 2), pruefstatus=o.pruefstatus) if o is not None else None
    t.trennung = dict(regelanteil=round(tr["regelanteil"], 2), laengsanbau=tr["laengsanbau"], ohne_trennung=ohne)
    if tr["laengsanbau"]:
        t.hinweise.append("Anbau über (fast) die ganze Länge angenommen: Rohrprofil aus Innenkontur + Wandstärke, "
                          "prüfen")
        t.sicherheit["profil"] = "unsicher"
    elif tr["regelanteil"] < REGEL_SICHER:
        t.hinweise.append(f"Rohrquerschnitt nur in {tr['regelanteil']:.0%} der Schnitte gleich, Trennung prüfen")
        t.sicherheit["profil"] = "unsicher"
    if tr["mehr_anbau"]:
        t.hinweise.append("Anbauteile schwerer als das Rohr, Trennung prüfen")
        t.sicherheit["profil"] = "unsicher"
    if tr["rest"]:
        t.hinweise.append(f"{tr['rest']} weitere Restkörper in der Rohrhülle nicht gemessen, prüfen")
    _anbau_beschreiben(t, tr["anbau"], "verschmolzen", netz)
    return t


UMFORM_HINWEIS = "nicht gelasert, Umformen als Zusatzarbeit prüfen; Länge = gerades Rohr vor dem Umformen (Näherung)"
UMFORM_FLAECHE_TOL = 0.25   # Querschnitt am Übergang: Wandfläche des Rohrs ± 25 %


def _schnittflaeche(lok, z, dicke=0.2):
    """Querschnittsfläche eines Körpers (Rohrsystem, Z = Achse) bei z: Volumen einer dünnen Scheibe / Dicke."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    xa, ya, _, xb, yb, _ = _hull_xy(lok)
    scheibe = BRepPrimAPI_MakeBox(gp_Pnt(xa - 1, ya - 1, z - dicke / 2), xb - xa + 2, yb - ya + 2, dicke).Shape()
    teil = _boolesch("common", lok, scheibe)
    return (_volumen(teil) / dicke if teil is not None else 0.0), teil


def _hull_xy(shape):
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    a, b = box.CornerMin(), box.CornerMax()
    return a.X(), a.Y(), a.Z(), b.X(), b.Y(), b.Z()


def _umform_art(lok, z_ende, r_aussen):
    """'eingezogen' (Ende enger), 'abgeflacht' (flach gedrückt) oder 'umgeformt' – aus dem Querschnitt am Ende."""
    _, teil = _schnittflaeche(lok, z_ende)
    if teil is None:
        return "umgeformt"
    xa, ya, _, xb, yb, _ = _hull_xy(teil)
    w, h = xb - xa, yb - ya
    if min(w, h) < 0.5 * max(w, h):
        return "abgeflacht"
    if max(w, h) < 2 * r_aussen - 0.5:
        return "eingezogen"
    return "umgeformt"


def _umgeformte_enden(t, tr, datei, koerper, netz):
    """Umgeformtes Rohrende (eingezogen, abgeflacht; Geometrie-Katalog E01/E02, Plan G5, Freigabe E2): die Trennung
    hält den umgeformten Teil hinter dem Ende für eine Kopfplatte, das Rohr wird zu kurz gemessen. Erkennung: ein
    Anbauteil ganz hinter einem Ende, das dort mit dem vollen Rohrquerschnitt (hohl, gleiche Wandfläche) anschließt.
    Dann wird das Rohr mit gerader Verlängerung um die Länge der Umformung neu gemessen (Zuschnitt vor dem Umformen),
    der umgeformte Teil erscheint in 3D wie in der STEP, ein Hinweis nennt die Zusatzarbeit. Sonst t unverändert."""
    if not t.laenge or t._rahmen is None or not tr["anbau"]:
        return t
    ax3 = _rohr_ax3(t)
    wand = _schnittflaeche(_transformiere(tr["rohr"], ax3), t.laenge / 2)[0]     # Wandfläche des Rohrs
    if wand <= 0:
        return t
    lg, tol = t.laenge, 0.01
    rohr, meld = tr["rohr"], []
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    for teil in tr["anbau"]:
        lok = _transformiere(teil, ax3)
        za, zb = _z_bereich(lok)
        if not (zb <= tol or za >= lg - tol):
            continue
        ende = "A" if zb <= tol else "B"
        z_an = -0.3 if ende == "A" else lg + 0.3
        fl, _ = _schnittflaeche(lok, z_an)
        if abs(fl - wand) > UMFORM_FLAECHE_TOL * wand:
            continue
        h = -za if ende == "A" else zb - lg
        art_ = _umform_art(lok, za + 0.3 if ende == "A" else zb - 0.3, t.abm_a / 2)
        # gerade Verlängerung: die Stirnflächen des Rohrs an diesem Ende um h längs der Achse herausziehen
        d = gp_Vec(*t.achse_global) * (-h if ende == "A" else h)
        stirn = [f for f in _liste(rohr, TopAbs_FACE)
                 if all(abs(_z_bereich(_transformiere(f, ax3))[k] - (0.0 if ende == "A" else lg)) < tol
                        for k in (0, 1))]
        if not stirn:
            return t
        for f in stirn:
            rohr = BRepAlgoAPI_Fuse(rohr, BRepPrimAPI_MakePrism(f, d).Shape()).Shape()
        meld.append((ende, art_, h, teil))
    if not meld:
        return t
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    u = ShapeUpgrade_UnifySameDomain(rohr, True, True, True)
    u.Build()
    sol = _liste(u.Shape(), TopAbs_SOLID)
    if len(sol) != 1:
        return t
    try:
        t2 = _profil_messen(sol[0], datei, koerper, netz)
    except Exception as e_:  # noqa: BLE001 – Neumessung darf die Messung nie stören: Grund als Hinweis
        t.hinweise.append(f"Umgeformtes Ende vermutet, Neumessung nicht möglich ({type(e_).__name__})")
        return t
    soll = lg + sum(h for _, _, h, _ in meld)
    if t2.profilform != t.profilform or getattr(t2, "_rahmen", None) is None or abs(t2.laenge - soll) > 0.5:
        return t
    tr["anbau"] = [a for a in tr["anbau"] if not any(a is m[3] for m in meld)]
    if t2.netz and not t2.netz.get("nur_linien") and t.netz and not t.netz.get("nur_linien"):
        # 3D-Flächen: das gerade Rohr wie in der Datei (erste Messung), nicht die gerade Verlängerung der Messform,
        # die sonst die echte Umformung verdeckt (Codex-Befund); Linien (Schneidweg) bleiben die der Neumessung
        _netz_flaechen_ersetzen(t2, t)
    for ende, art_, h, teil in meld:
        # Ende A der Neumessung kann am anderen Ende liegen: Seite über die Lage im neuen System bestimmen
        za_neu = _z_bereich(_transformiere(teil, _rohr_ax3(t2)))[0]
        seite = "A" if za_neu < t2.laenge / 2 else "B"
        t2.hinweise.append(f"Ende {seite} {art_} (Umformung {h:.0f} mm lang): {UMFORM_HINWEIS}".replace(".", ","))
        if t2.netz and not t2.netz.get("nur_linien"):
            try:
                lok = _transformiere(teil, _rohr_ax3(t2))
                faces = TopTools_IndexedMapOfShape()
                for f in _liste(lok, TopAbs_FACE):
                    faces.Add(f)
                # Netz: die gerade Verlängerung ist Messform; die echte Umformung aus der Datei darüber legen
                _netz_anhaengen(t2.netz, dreiecksnetz(lok, faces, {i: "A" for i in range(1, faces.Extent() + 1)},
                                                      [], _z_bereich(_transformiere(sol[0], _rohr_ax3(t2)))[0],
                                                      max(t2.abm_a, t2.abm_b), voll=True))
            except Exception as e_:  # noqa: BLE001 – 3D dann ohne Umformung, Messung bleibt: Grund als Hinweis
                t2.hinweise.append(f"Umformung in 3D nicht dargestellt ({type(e_).__name__})")
    t2.umformungen = [dict(art=a, laenge=round(h, 1)) for _, a, h, _ in meld]
    return t2


def _netz_flaechen_ersetzen(t_neu, t_alt):
    """Dreiecke (mit Flächenkatalog) von t_neu.netz durch die von t_alt.netz ersetzen, umgerechnet vom Rohrsystem
    t_alt in das von t_neu (beide Netze: Ursprung Ende A, siehe _rohr_ax3). Linien und alle anderen Einträge bleiben."""
    a, b = gp_Trsf(), gp_Trsf()
    a.SetTransformation(_rohr_ax3(t_alt))
    b.SetTransformation(_rohr_ax3(t_neu))
    m = b.Multiplied(a.Inverted())
    alt, neu = t_alt.netz, t_neu.netz
    pa = alt["p"]
    p = []
    for i in range(0, len(pa), 3):
        q = gp_Pnt(pa[i], pa[i + 1], pa[i + 2]).Transformed(m)
        p += [round(q.X(), 2), round(q.Y(), 2), round(q.Z(), 2)]
    neu["p"], neu["t"] = [], {}
    if "fk" in neu:
        neu["fk"], neu["tf"] = [], {}
    dazu = dict(p=p, t=alt["t"], l={})
    if "fk" in alt:
        dazu.update(fk=alt["fk"], tf=alt.get("tf") or {})
    _netz_anhaengen(neu, dazu)


def _ist_rohr(t):
    return getattr(t, "_rahmen", None) is not None or getattr(t, "_rohr", False)


def _beruehrende_anbauteile(teile, koerper, netz, rahmen=None):
    """Baugruppe: eigene Körper (Bleche, Rundstahl/Bolzen, nicht messbare), die ein gemessenes Hohlprofil berühren,
    sind dessen Anbauteile (Patrick 22.10.2026, F2 a: sie bleiben zusätzlich eigene Positionen). Rohre, die andere
    Rohre berühren (Gestell), bleiben unberührt. rahmen(t): Abwicklung eines Rohrs, dessen _rahmen fehlt (in einem
    anderen Prozess gemessen); wird nur für Rohre mit Anbauteil gebraucht."""
    rohre = [(t, k) for t, (art, k) in zip(teile, koerper) if _ist_rohr(t)]
    andere = [(t, k) for t, (art, k) in zip(teile, koerper) if art != "Flächenmodell offen" and
              not _ist_rohr(t) and (t.bauteiltyp in ("Blech", "Blech gekantet") or
                                    t.profilform in ("Rundstahl", "Vierkantstahl", ""))]
    huellen = {}
    for t, k in rohre:
        if not andere:
            break
        solid = t._rahmen["solid"] if getattr(t, "_rahmen", None) is not None else k
        rb = Bnd_Box()
        BRepBndLib.Add_s(solid, rb, False)
        rb.Enlarge(max(ANBAU_KONTAKT, NAHT_SPALT))
        for ia, (ta, ka) in enumerate(andere):
            kb = huellen.get(ia)
            if kb is None:      # CAD-Kern 3.0: Hülle je Körper einmal (bisher für jedes Rohr neu, Rohre × Teile)
                kb = huellen[ia] = Bnd_Box()
                BRepBndLib.Add_s(ka, kb, False)
            if rb.IsOut(kb):
                continue
            if getattr(t, "_rahmen", None) is None:
                if rahmen is None or rahmen(t) is None:
                    break
                solid = t._rahmen["solid"]
            abstand = _abstand(solid, ka, max(ANBAU_KONTAKT, NAHT_SPALT))
            if abstand is None:
                continue
            spalt = abstand if abstand > ANBAU_KONTAKT else 0.0
            vorher = len(t.anbauteile)
            try:
                # Spalt (Patrick 26.10.2026): eine an das Rohr geschobene Kopie beschreiben, so liegt die Gravur genau
                # unter dem Blech auf der Rohrwand; das Teil selbst bleibt, wo es ist
                k_ = _an_schieben(ka, _abstand(solid, ka, max(ANBAU_KONTAKT, NAHT_SPALT), True)) if spalt else ka
                _anbau_beschreiben(t, [TopoDS.Solid(k_)], f"Körper {ta.koerper}", netz, mit_flaechen=False)
            except Exception:  # Beschreibung gescheitert: Teil bleibt wie gemessen
                t.hinweise.append(f"Körper {ta.koerper} berührt das Rohr, Lage nicht bestimmbar, prüfen")
                continue
            if spalt and len(t.anbauteile) > vorher:
                d = t.anbauteile[-1]
                d["spalt"] = round(spalt, 2)
                d["hinweis"] = (d["hinweis"] + "; " if d["hinweis"] else "") + f"Spalt {_mm(spalt)} mm zum Rohr"
                if d["vertrauen"] == "sicher":
                    d["vertrauen"] = "prüfen"
                    t.hinweise.append(f"Anbauteil {d['nr']} ({d['art']}) mit Spalt {_mm(spalt)} mm zum Rohr, prüfen")
                    t.sicherheit["anbauteile"] = "unsicher"


NAHT_KONTAKT = 0.1          # mm: zwei Körper berühren sich (Nahtkandidat), wenn sie so nah beieinander liegen
NAHT_SPALT = 3.0            # mm: Spalt bis hier ist noch ein Schweißstoß (Naht und Gravur, Einstellung step_naht_spalt)
NAHT_SPALT_RAND = 0.05      # mm: so weit greift der aufgedickte Körper über den Spalt in das andere Teil
NAHT_PAARE_MAX = 5000       # höchstens so viele Paare mit überlappenden Hüllquadern prüfen (große Baugruppen)
NAHT_ENDE = 2.0             # mm: Kontakt gilt als am Rohrende, wenn er so nah am Ende liegt (entlang der Achse)


def _naht_dicke(t):
    for w in (t.wandstaerke, (t.blech or {}).get("dicke") if isinstance(t.blech, dict) else None):
        if isinstance(w, (int, float)) and w > 0:
            return float(w)
    return None


def _am_ende(t, punkt, spalt=0.0):
    """'A'/'B', wenn punkt (Schwerpunkt des Kontakts) an einem Rohrende liegt, sonst None (oder ohne Achse). spalt:
    das Rohrende darf so viel weiter vor dem anderen Teil enden."""
    if not t.achse_global or not t.ende_a_global or not t.laenge:
        return None
    z = sum((punkt[i] - t.ende_a_global[i]) * t.achse_global[i] for i in range(3))
    if abs(z) <= NAHT_ENDE + spalt + 1e-6:
        return "A"
    if abs(z - t.laenge) <= NAHT_ENDE + spalt + 1e-6:
        return "B"
    return None


def _auf_achse(t, punkt):
    """True, wenn punkt nahe der Achse des Rohrs t liegt (innerhalb ¼ des kleineren Außenmaßes) und das Rohr einen
    Außenumfang hat: eine Berührung rundum hat ihre Mitte auf der Achse."""
    if not _ist_rohr(t) or not t.achse_global or not t.ende_a_global or not t.kontur_umfang:
        return False
    v = gp_Vec(gp_Pnt(*t.ende_a_global), gp_Pnt(*punkt))
    return v.Crossed(gp_Vec(*t.achse_global)).Magnitude() < min(t.abm_a, t.abm_b or t.abm_a) / 4


def _mm(v):
    return f"{v:.1f}".replace(".", ",")


ABSTAND_FILTERN = True      # Abstand zweier Körper nur über die Flächen im Nahbereich (False = wie vor 11.11.2026)
ABSTAND_RAND = 1.0          # mm: Nahbereich = Hüllquader des anderen Körpers + Grenze + so viel


def _nahe_flaechen(k, bereich):
    """Flächen von k, deren Hüllquader den Bereich (Bnd_Box) berührt, als Verbund; dazu ihre Anzahl."""
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    c, bb, n = TopoDS_Compound(), BRep_Builder(), 0
    bb.MakeCompound(c)
    for f in _liste(k, TopAbs_FACE):
        fb = Bnd_Box()
        BRepBndLib.Add_s(f, fb, False)
        if not fb.IsOut(bereich):
            bb.Add(c, f)
            n += 1
    return c, n


def _innen_liegend_koerper(a, b):
    """Liegt Körper b (ein Eckpunkt genügt) im Inneren des Volumenkörpers a?"""
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN
    ecken = _liste(b, TopAbs_VERTEX)
    if not ecken or a.ShapeType() != TopAbs_SOLID:
        return True         # nicht prüfbar: sicherheitshalber ganz messen wie bisher
    return BRepClass3d_SolidClassifier(a, BRep_Tool.Pnt_s(TopoDS.Vertex(ecken[0])), 1e-7).State() == TopAbs_IN


def _abstand(ka, kb, grenze, punkte=False):
    """Kleinster Abstand der Körper ka und kb wie BRepExtrema_DistShapeShape(ka, kb).Value(), None, wenn er größer
    als grenze ist (oder nicht bestimmbar). Messung 11.11.2026 (Fahrgestell: 238 Paare, 400 s Abstand, der Abschluss
    lief ins Zeitlimit und die Baugruppe blieb ohne Nähte): ein Abstand bis grenze liegt zwischen Flächen, die
    jeweils im Hüllquader des anderen Körpers (+ grenze) liegen; nur diese werden gemessen (auf allen Kernen), bis
    20× schneller, gleicher Wert. Liegt ein Körper ganz im anderen (OpenCascade: Abstand 0), wird wie bisher der ganze Körper gemessen.
    punkte=True: stattdessen das BRepExtrema-Ergebnis (nächste Punkte für _an_schieben, ein Kern, immer gleich)."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape

    def ganz():
        d = BRepExtrema_DistShapeShape(ka, kb)
        if punkte:
            return d if d.IsDone() else None
        return d.Value() if d.IsDone() and d.Value() <= grenze else None
    if not ABSTAND_FILTERN:
        return ganz()
    ba, bb = Bnd_Box(), Bnd_Box()
    BRepBndLib.Add_s(ka, ba, False)
    BRepBndLib.Add_s(kb, bb, False)
    ba.Enlarge(grenze + ABSTAND_RAND)
    bb.Enlarge(grenze + ABSTAND_RAND)
    fa, na = _nahe_flaechen(ka, bb)
    fb, nb = _nahe_flaechen(kb, ba)
    wert = None
    if na and nb:
        d = BRepExtrema_DistShapeShape()
        d.SetMultiThread(not punkte)    # im Abschluss rechnet nur ein Prozess: alle Kerne (Wert gleich, Punkte nicht)
        d.LoadS1(fa)
        d.LoadS2(fb)
        d.Perform()
        if not d.IsDone():
            return ganz()
        wert = d.Value()
    if wert is None or wert > 0:
        if _innen_liegend_koerper(ka, kb) or _innen_liegend_koerper(kb, ka):
            return ganz()
    if punkte:
        return d if wert is not None else ganz()
    return wert if wert is not None and wert <= grenze else None


def _beruehrung(ka, kb, kontakt):
    """Schnitt BRepAlgoAPI_Section(ka, kb) (gebaut), wenn er beweist, dass sich die Körper berühren: ein Punkt auf
    einer Schnittkante liegt so nah an beiden Körpern, dass ihr Abstand höchstens kontakt ist (Dreiecksungleichung:
    Abstand(ka, kb) ≤ Abstand(p, ka) + Abstand(p, kb)); sonst None. 21.11.2026: _naht_paar maß erst den Abstand der
    ganzen Körper (MASTER TOWER/Pizza-Ofen ein Viertel der Messzeit) und schnitt danach bei Berührung ohnehin; der
    Schnitt zuerst erspart bei sich berührenden Paaren die Abstandsmessung, Ergebnis gleich (Spalt 0, gleicher Schnitt)."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    sec = BRepAlgoAPI_Section(ka, kb)
    sec.Build()
    if not sec.IsDone():
        return None
    for e in _liste(sec.Shape(), TopAbs_EDGE):
        c = BRepAdaptor_Curve(TopoDS.Edge(e))
        v = BRepBuilderAPI_MakeVertex(c.Value((c.FirstParameter() + c.LastParameter()) / 2)).Vertex()
        summe = 0.0
        for k in (ka, kb):
            d = BRepExtrema_DistShapeShape(v, k)
            if not d.IsDone():
                return None
            summe += d.Value()
        return sec if summe <= kontakt else None
    return None


def _an_schieben(k, dist):
    """Kopie von k, um den kürzesten Abstand an das andere Teil geschoben (berührt es dann); dist =
    BRepExtrema_DistShapeShape(anderes Teil, k)."""
    tr = gp_Trsf()
    tr.SetTranslation(gp_Vec(dist.PointOnShape2(1), dist.PointOnShape1(1)))
    return BRepBuilderAPI_Transform(k, tr, True).Shape()


def _spalt_huelle(k, spalt):
    """Körper k um spalt + NAHT_SPALT_RAND aufgedickt (überbrückt den Spalt), None, wenn OpenCascade scheitert."""
    from OCP.BRepOffset import BRepOffset_Skin
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffsetShape
    from OCP.GeomAbs import GeomAbs_Arc
    try:
        mk = BRepOffsetAPI_MakeOffsetShape()
        mk.PerformByJoin(k, spalt + NAHT_SPALT_RAND, 1e-3, BRepOffset_Skin, False, False, GeomAbs_Arc)
        return mk.Shape() if mk.IsDone() else None
    except Exception:  # Aufdicken ist nur ein Hilfsmittel
        return None


def _naht_knoten(a, b, struktur):
    """Kleinster gemeinsamer Knoten der beiden Körper in der Baugruppenstruktur (oder None ohne Struktur)."""
    if not struktur or not a.knoten or not b.knoten:
        return None
    eltern = {k["id"]: k["eltern"] for k in struktur.get("knoten", [])}

    def kette(k):
        out = []
        while k:
            out.append(k)
            k = eltern.get(k)
        return out
    ka = kette(a.knoten)
    return next((k for k in kette(b.knoten) if k in ka), None)


NAHT_LINIE_SCHRITT = 5.0      # mm je Stützpunkt des Nahtverlaufs (3D-Ansicht), höchstens 24 Abschnitte je Kante


def _zug_ordnen(zug):
    """Geschlossener Berührungszug (jedes Ende trifft ein anderes): mit der kleinsten Kante beginnen, Umlauf
    in der Richtung, die die kleinere Folge ergibt. Messung 11.11.2026: bei Spalt-Nähten (aufgedickter Körper) begann der Ring je Programmlauf bei
    einer anderen Kante (Bagger.STEP Körper 17+37: gleiche Linien, andere Reihenfolge, andere Prüfpunkte der
    Erreichbarkeit)."""
    if len(zug) < 2:
        return zug
    enden = [e for z in zug for e in (z[:3], z[-3:])]
    if any(not any(j != i and max(abs(u - v) for u, v in zip(e, f)) <= 0.15 for j, f in enumerate(enden))
           for i, e in enumerate(enden)):
        return zug          # offen: ein Ende ohne Gegenstück (Linien auf 0,1 mm gerundet)
    def ab_kleinster(z):
        i = min(range(len(z)), key=z.__getitem__)
        return z[i:] + z[:i]
    return min(ab_kleinster(zug), ab_kleinster(zug[::-1]))      # Umlaufsinn wechselte ebenfalls


def _naht_linie(c, laenge):
    """Kante als Linienzug [x, y, z, x, y, z, …] in Dateilage, auf 0,1 mm gerundet (Nahtverlauf, STEP-JSON 1.16)."""
    n = max(1, min(24, int(math.ceil(laenge / NAHT_LINIE_SCHRITT))))
    if c.GetType() == GeomAbs_Line:
        n = 1
    t0, t1 = c.FirstParameter(), c.LastParameter()
    out = []
    for i in range(n + 1):
        p = c.Value(t0 + (t1 - t0) * i / n)
        out += [round(p.X(), 1), round(p.Y(), 1), round(p.Z(), 1)]
    return out


NAHT_STICH_AB = 300.0       # mm: gerade Längsnaht ab hier: Hinweis "Stichnaht möglich" (Patrick 03.11.2026)
NAHT_PARALLEL = 0.999       # |cos| der Achsen: Rohre liegen parallel
NAHT_KANTE_PARALLEL = 0.99  # |cos| Kante zu Achse: Kante läuft längs


def _kasten(t):
    return _ist_rohr(t) and t.profilform in ("Quadratrohr", "Rechteckrohr") and t.achse_global and t.x_global


def _breite_in(t, q):
    """Außenmaß eines Kastenrohrs in Richtung q (Einheitsvektor quer zur Achse)."""
    x = t.x_global
    y = [t.achse_global[1] * x[2] - t.achse_global[2] * x[1], t.achse_global[2] * x[0] - t.achse_global[0] * x[2],
         t.achse_global[0] * x[1] - t.achse_global[1] * x[0]]
    return abs(sum(a * b for a, b in zip(q, x))) * t.abm_a + abs(sum(a * b for a, b in zip(q, y))) * (t.abm_b or t.abm_a)


def _ueberstand(ta, tb, ea, eb):
    """Kastenrohr steht mit dem Ende quer auf einem schmaleren Kastenrohr (Patrick 03.11.2026): geschweißt werden nur
    die beiden Wände, die quer über das andere Rohr laufen, je über dessen Breite. (Länge, Aufteilung) oder None."""
    if bool(ea) == bool(eb):
        return None
    st, auf = (ta, tb) if ea else (tb, ta)
    if not (_kasten(st) and _kasten(auf)):
        return None
    a, s = auf.achse_global, st.achse_global
    q = [a[1] * s[2] - a[2] * s[1], a[2] * s[0] - a[0] * s[2], a[0] * s[1] - a[1] * s[0]]
    n = math.sqrt(sum(v * v for v in q))
    if n < 0.99:                  # nur rechtwinklig aufgesetzt
        return None
    q = [v / n for v in q]
    breit_auf, breit_st = _breite_in(auf, q), _breite_in(st, q)
    if breit_st <= breit_auf + 1.0:
        return None
    return 2 * breit_auf, (f"2 × {_mm(breit_auf)} mm (Rohr {_mm(breit_st)} mm steht über, nur die aufliegenden "
                           f"Wände)")


def _laengsnaht(ta, tb, zug):
    """Berührung längs (Patrick 03.11.2026): zwei parallele Rohre nebeneinander = nur die Längsnähte ohne die kurzen
    Stirnseiten; Blech hochkant (Lasche) = ohne die Stirnseiten in Blechdicke. zug: Linienzüge des längsten
    Berührungszugs. (Länge, Aufteilung, Stichnaht möglich) oder None."""
    kanten = []
    for z in zug or ():
        p = [z[i:i + 3] for i in range(0, len(z) - 2, 3)]
        lg = sum(math.dist(u, v) for u, v in zip(p, p[1:]))
        gerade = len(p) == 2 and lg > 0
        kanten.append((lg, [(p[-1][i] - p[0][i]) / lg for i in range(3)] if gerade else None))
    if len(kanten) < 3:
        return None
    if _ist_rohr(ta) and _ist_rohr(tb) and ta.achse_global and tb.achse_global and \
            abs(sum(x * y for x, y in zip(ta.achse_global, tb.achse_global))) > NAHT_PARALLEL:
        laengs = [lg for lg, d in kanten if d and abs(sum(x * y for x, y in zip(d, ta.achse_global))) >
                  NAHT_KANTE_PARALLEL]
        if not laengs or len(laengs) == len(kanten):
            return None
        lg = sum(laengs)
        text = f"{len(laengs)} × {_mm(lg / len(laengs))} mm Längsnaht (ohne Stirnseiten)"
        stich = min(laengs) >= NAHT_STICH_AB
        return lg, text + (", Stichnaht möglich" if stich else ""), stich
    for blech in (ta, tb):
        d = _naht_dicke(blech) if not _ist_rohr(blech) and blech.bauteiltyp in ("Blech", "Blech gekantet") else None
        if not d:
            continue
        stirn = [lg for lg, r in kanten if r and abs(lg - d) < 0.3]
        rest = [lg for lg, r in kanten if not (r and abs(lg - d) < 0.3)]
        if stirn and rest:
            lg = sum(rest)
            return lg, (f"{len(rest)} × {_mm(lg / len(rest))} mm (Stirnseiten {len(stirn)} × {_mm(d)} mm ohne Naht)"
                        if len(set(round(x) for x in rest)) == 1 else
                        f"{_mm(lg)} mm (Stirnseiten {len(stirn)} × {_mm(d)} mm ohne Naht)"), False
    return None


def _naht_paar(ta, ka, tb, kb, struktur, rahmen):
    """Nahtkandidat zwischen zwei Körpern (siehe _nahtkandidaten) oder None ohne Berührung mit Länge."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    sec, spalt = _beruehrung(ka, kb, NAHT_KONTAKT), 0.0     # Berührung bewiesen: Spalt 0, Schnitt schon gebaut
    if sec is None:
        abstand = _abstand(ka, kb, max(NAHT_KONTAKT, NAHT_SPALT))
        if abstand is None:
            return None
        spalt = abstand if abstand > NAHT_KONTAKT else 0.0
        if spalt:
            klein_b = _volumen(kb) <= _volumen(ka)
            huelle = _spalt_huelle(kb if klein_b else ka, spalt)
            if huelle is not None:
                sec = BRepAlgoAPI_Section(ka if klein_b else kb, huelle)
            else:       # Aufdicken gescheitert: b an a schieben (gleiche Länge bei ebener Auflage)
                sec = BRepAlgoAPI_Section(ka, _an_schieben(kb, _abstand(ka, kb, max(NAHT_KONTAKT, NAHT_SPALT), True)))
        else:
            sec = BRepAlgoAPI_Section(ka, kb)
        sec.Build()
    if not sec.IsDone():
        return None
    kanten = TopTools_HSequenceOfShape()
    for e in _liste(sec.Shape(), TopAbs_EDGE):
        kanten.Append(e)
    if kanten.Length() == 0:
        return None
    draehte = ShapeAnalysis_FreeBounds.ConnectEdgesToWires_s(kanten, 0.01, False)
    laengen, mitte, gesamt, zuege, schwer = [], [0.0, 0.0, 0.0], 0.0, [], [0.0, 0.0, 0.0]
    for w in range(1, draehte.Length() + 1):
        lw, zug = 0.0, []
        for e in _liste(draehte.Value(w), TopAbs_EDGE):
            c = BRepAdaptor_Curve(TopoDS.Edge(e))
            lg = kurvenlaenge(c)
            p = c.Value((c.FirstParameter() + c.LastParameter()) / 2)
            for n, v in enumerate((p.X(), p.Y(), p.Z())):
                mitte[n] += v * lg
            for k in range(8):      # Schwerpunkt der Kanten (ganze Kreise: Mitte auf der Achse)
                q = c.Value(c.FirstParameter() + (c.LastParameter() - c.FirstParameter()) * (k + 0.5) / 8)
                for n, v in enumerate((q.X(), q.Y(), q.Z())):
                    schwer[n] += v * lg / 8
            gesamt += lg
            lw += lg
            zug.append(_naht_linie(c, lg))
        laengen.append(lw)
        zuege.append(_zug_ordnen(zug))
    if not laengen or max(laengen) < 0.5:
        return None        # nur Punkt- oder Linienberührung ohne Länge
    # längster Berührungszug; gleich lange (symmetrische Berührung, z. B. beide Seiten eines Blechs) nach Lage
    # entscheiden: vorher gewann der erste, und die Reihenfolge der Züge hing vom Zufallsstand des Programmlaufs ab
    # (gleiche Datei, andere Nahtlinie; Messung 10.11.2026, Grab.STEP Körper 1+8)
    laengster = min((i for i, lg in enumerate(laengen) if lg >= max(laengen) * (1 - 1e-6)),
                    key=lambda i: [round(v, 3) for z in zuege[i] for v in z])
    mitte = [v / gesamt for v in mitte] if gesamt else mitte
    ea, eb = _am_ende(ta, mitte, spalt), _am_ende(tb, mitte, spalt)
    if ea and eb:
        cos = abs(sum(x * y for x, y in zip(ta.achse_global, tb.achse_global)))
        stossart = "Stumpfnaht" if cos > 0.999 else "Ecknaht"
    else:
        stossart = "Kehlnaht"
    # Rohrende auf dem anderen Teil: Naht rundum = Schnittlänge dieses Endes (die Berührung selbst ist bei
    # gleich breiten Rohren wegen der Eckradien kürzer)
    enden = [x for t, e in ((ta, ea), (tb, eb)) if e
             for x in [t.ende_a if e == "A" else t.ende_b] if isinstance(x, (int, float)) and x > 0]
    laenge = min(enden) if enden else max(laengen)
    # Rohr durch ein Blech gesteckt (Mitte der Berührung auf der Rohrachse, nicht am Ende): rundum, beidseitig
    # (Plan S8); Länge = Außenumfang des Rohrs, je Seite eine Naht
    schwer = [v / gesamt for v in schwer] if gesamt else schwer
    durch = next((t for t, e, o in ((ta, ea, tb), (tb, eb, ta)) if not e and not _ist_rohr(o)
                  and _auf_achse(t, schwer)), None)
    aufteilung, stich = None, False
    if durch is not None and not ea and not eb:
        laenge = durch.kontur_umfang
        aufteilung = f"rundum {_mm(laenge)} mm je Seite (Rohr durch Blech)"
    elif enden:
        aufteilung = f"rundum {_mm(laenge)} mm (Rohrende)"
        ueber = _ueberstand(ta, tb, ea, eb)
        if ueber:
            laenge, aufteilung = ueber
    else:
        genauer = _laengsnaht(ta, tb, zuege[laengster])
        if genauer:
            laenge, aufteilung, stich = genauer
    dicken = [d for d in (_naht_dicke(ta), _naht_dicke(tb)) if d]
    k_ = dict(teile=[ta.koerper, tb.koerper], knoten=_naht_knoten(ta, tb, struktur),
              laenge_mm=round(laenge, 1), stossart=stossart,
              dicke_mm=round(min(dicken), 2) if dicken else None, status="prüfen",
              linien=zuege[laengster])
    if len(dicken) == 2:          # dickere Wand für das Mindest-a √t − 0,5 (STEP-JSON 1.22)
        k_["dicke_max_mm"] = round(max(dicken), 2)
    if spalt:
        k_["spalt_mm"] = round(spalt, 2)
    if durch is not None and not ea and not eb:
        k_["beidseitig"] = True
    if aufteilung:            # Aufteilung der Länge (STEP-JSON 1.26, Patrick 03.11.2026)
        k_["aufteilung"] = aufteilung
    if stich:
        k_["stichnaht_moeglich"] = True
    if stossart == "Kehlnaht" and bool(ea) != bool(eb):
        try:
            st = _stoss(tb if eb else ta, eb or ea, ta if eb else tb, mitte, rahmen)
        except Exception:  # Lage des Stoßes ist nur ein Vorschlag: nie die Nahtkandidaten verhindern
            st = None
        if st:
            k_["stoss"] = st
    return k_


def _nahtkandidaten(teile, koerper, struktur=None, rahmen=None, stand=None):
    """Mögliche Schweißnähte einer Baugruppe: je Paar sich berührender Volumenkörper ein Kandidat
    {teile [a, b] (Körpernummern), knoten, laenge_mm, stossart, dicke_mm, status 'prüfen', linien (Nahtverlauf:
    je Kante des längsten Berührungszugs ein Linienzug in Dateilage)}. Länge = Schnittlänge
    des Rohrendes, das auf dem anderen Teil sitzt, sonst längster Linienzug der Berührung (Umfang der
    Kontaktfläche); Stoßart: Rohrende an Rohrende in einer
    Flucht = Stumpfnaht, Enden über Eck (Gehrung) = Ecknaht, sonst Kehlnaht; Dicke = dünnere Wand bzw. Blechdicke.
    Nur Vorschlag: übernommen wird erst nach Bestätigung (Schweißbaugruppen). Sitzt genau ein Rohrende auf einem
    anderen Rohr, beschreibt "stoss" die Lage (_stoss; rahmen(t) wie bei _beruehrende_anbauteile).
    Spalt bis NAHT_SPALT (Patrick 26.10.2026: Blech mit Spalt zum Rohr bekam keine Naht): der kleinere Körper wird um
    den Spalt aufgedickt und mit dem anderen geschnitten (Nahtverlauf auf dem anderen Teil), der Kandidat trägt
    "spalt_mm". stand (dict): "vollstaendig" = False, wenn wegen NAHT_PAARE_MAX nicht alle Paare geprüft wurden."""
    koerper_ = [(t, k) for t, (art, k) in zip(teile, koerper) if art != "Flächenmodell offen" and t.koerper]
    if len(koerper_) < 2:
        return []
    boxen = []
    for t, k in koerper_:
        bb = Bnd_Box()
        BRepBndLib.Add_s(k, bb, False)
        bb.Enlarge(max(NAHT_KONTAKT, NAHT_SPALT))
        boxen.append(bb)
    out, paare = [], 0
    for i, j in _ueberlappende_paare(boxen):
        paare += 1
        if paare > NAHT_PAARE_MAX:
            if stand is not None:
                stand["vollstaendig"] = False
            return out
        (ta, ka), (tb, kb) = koerper_[i], koerper_[j]
        try:
            k_ = _naht_paar(ta, ka, tb, kb, struktur, rahmen)
        except Exception as f:  # ein Paar darf die übrigen Nahtkandidaten nie verhindern (Patrick 04.11.2026)
            if stand is not None:
                stand.setdefault("fehler", []).append(f"Körper {ta.koerper}/{tb.koerper}: {f or type(f).__name__}")
            continue
        if k_ is not None:
            out.append(k_)
    return out


def _ueberlappende_paare(boxen, rand=1e-6):
    """Alle Paare (i, j), i < j, deren Hüllquader sich überlappen (not boxen[i].IsOut(boxen[j])), in derselben
    Reihenfolge wie die doppelte Schleife über i und j (CAD-Kern 3.0, räumliche Suche). Statt n²/2 Vergleichen in
    Python: nach der x-Lage sortiert nur Quader prüfen, die sich in x überschneiden (Sweep), dann je Paar wie bisher
    exakt mit IsOut. rand: Sicherheitszuschlag der Vorauswahl, entscheidend bleibt IsOut."""
    lage = []
    for i, b in enumerate(boxen):
        if b.IsVoid():
            continue                    # leere Hülle: IsOut ist immer wahr
        a, e = b.CornerMin(), b.CornerMax()       # mit Zuschlag (Gap) wie IsOut
        x0, y0, z0, x1, y1, z1 = a.X(), a.Y(), a.Z(), e.X(), e.Y(), e.Z()
        lage.append((x0, x1, y0, y1, z0, z1, i))
    lage.sort()
    paare, aktiv = [], []
    for x0, x1, y0, y1, z0, z1, i in lage:
        aktiv = [a for a in aktiv if a[1] >= x0 - rand]
        for a in aktiv:
            if a[2] <= y1 + rand and y0 <= a[3] + rand and a[4] <= z1 + rand and z0 <= a[5] + rand:
                paare.append((min(i, a[6]), max(i, a[6])))
        aktiv.append((x0, x1, y0, y1, z0, z1, i))
    paare.sort()
    return [(i, j) for i, j in paare if not boxen[i].IsOut(boxen[j])]


ERREICH_WEG = 150.0         # mm: so weit muss der Brenner vom Nahtpunkt aus frei sein (Brennerlänge, Plan V3)
ERREICH_START = 0.5         # mm: Strahl beginnt so weit vom Nahtpunkt (Berührung der Teile selbst zählt nicht)
ERREICH_NAH = 5.0           # mm: Nahtbereich; die beiden Teile der Naht sperren erst ab hier (Brennerabstand)
ERREICH_RICHTUNGEN = 48     # Brennerrichtungen je Nahtpunkt (gleichmäßig auf der Kugel)
ERREICH_PUNKTE = 6          # Nahtpunkte je Kandidat (entlang des Nahtverlaufs)
ERREICH_GUT = 6             # freie Richtungen je Punkt ab hier: Zugänglichkeit gut (Raum für den Brennerwinkel)
ERREICH_SEITE = 0.1         # Richtung zählt für eine Lage, wenn sie etwas von oben kommt (unten liegt der Tisch)
# Rechenschrittgrenze statt Zeitbudget (Algorithmus 2.0 Paket 6, AA-06: bisher 20 s bzw. 60 s je Baugruppe, das
# Ergebnis hing an der Rechnerlast): höchstens so viele Strahltests je Baugruppe, danach keine weiteren Kandidaten
# (Feld fehlt dann, stand["erreichbar_vollstaendig"] = False). Gemessen 11.12.2026: 0,16 ms je Strahltest, 120.000
# ≈ 19 s wie die alten 20 s; größte Prüfdatei (S04 Gestell, 14 Nähte) braucht 5.634 – alle Prüf-STEPs vollständig.
ERREICH_STRAHLEN = 120_000
SEITEN = (("+Z", (0, 0, 1)), ("-Z", (0, 0, -1)), ("+X", (1, 0, 0)), ("-X", (-1, 0, 0)), ("+Y", (0, 1, 0)),
          ("-Y", (0, -1, 0)))


def _kugel_richtungen(n=ERREICH_RICHTUNGEN):
    """n Einheitsvektoren gleichmäßig auf der Kugel (Fibonacci), nie genau entlang einer Achse."""
    out, g = [], math.pi * (3 - math.sqrt(5))
    for i in range(n):
        z = 1 - (2 * i + 1) / n
        r = math.sqrt(max(0.0, 1 - z * z))
        out.append((r * math.cos(g * i + 0.3), r * math.sin(g * i + 0.3), z))
    return out


def _naht_punkte(linien, n=ERREICH_PUNKTE):
    """n Punkte gleichmäßig entlang der Linienzüge eines Kandidaten (nicht an den Enden)."""
    stuecke = []
    for z in linien or ():
        pk = [tuple(z[i:i + 3]) for i in range(0, len(z) - 2, 3)]
        stuecke += [(a, b, math.dist(a, b)) for a, b in zip(pk, pk[1:]) if math.dist(a, b) > 1e-9]
    gesamt = sum(x[2] for x in stuecke)
    if not gesamt:
        return []
    out, s, i = [], 0.0, 0
    for k in range(n):
        ziel = gesamt * (k + 0.5) / n
        while i < len(stuecke) - 1 and s + stuecke[i][2] < ziel:
            s += stuecke[i][2]
            i += 1
        a, b, lg = stuecke[i]
        t = min(1.0, max(0.0, (ziel - s) / lg))
        out.append(tuple(a[j] + (b[j] - a[j]) * t for j in range(3)))
    return out


def _erreichbarkeit(naehte, teile, koerper, stand=None, strahlen=ERREICH_STRAHLEN):
    """Erreichbarkeit je Nahtkandidat für den Schweißbrenner (Plan Schweißbaugruppen 28.10.2026, Schritt 4 = V3):
    an ERREICH_PUNKTE Punkten des Nahtverlaufs je ERREICH_RICHTUNGEN Strahlen bis ERREICH_WEG gegen alle Körper der
    Baugruppe. Die beiden Teile der Naht sperren eine Richtung erst ab ERREICH_NAH (dort darf der Strahl nicht in
    ihrem Material liegen, sonst gesperrt), alle anderen ab ERREICH_START.
    Setzt je Kandidat "zugang" = gut (jeder Punkt mindestens ERREICH_GUT freie Richtungen), eingeschränkt (jeder
    Punkt frei, aber enger), schlecht (ein Teil der Punkte ohne freie Richtung), nicht erreichbar (kein Punkt frei),
    "erreichbar" (Anteil freier Punkte) und "seiten" = je freiem Punkt die Lagen (+Z, -Z, +X …: diese Achse zeigt
    nach oben), in denen er eine freie Richtung von oben oder seitlich hat (nicht von unten, dort liegt der Tisch);
    daraus rechnet das Programm die Wendevorgänge (baugruppe.wenden_aus_step). Nur Vorschlag;
    nach strahlen Strahltests (Rechenschrittgrenze ERREICH_STRAHLEN) fehlen die Felder bei den übrigen Kandidaten
    (stand["erreichbar_vollstaendig"] = False); stand["erreich_strahlen"] = verbrauchte Strahltests."""
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Lin
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN
    koerper_, nummer = [], {}
    for t, (art, k) in zip(teile, koerper):
        if art != "Flächenmodell offen" and t.koerper:
            b = Bnd_Box()
            BRepBndLib.Add_s(k, b, False)
            nummer[t.koerper] = len(koerper_)
            koerper_.append((k, b))
    if not naehte or len(koerper_) < 2:
        return
    schnitt, lage = {}, {}
    zaehler = [0]

    def frei(i, p, d, eigen):
        zaehler[0] += 1
        k, b = koerper_[i]
        lin = gp_Lin(gp_Pnt(*p), gp_Dir(*d))
        if b.IsOut(lin):
            return True
        if eigen:
            q = gp_Pnt(*(p[j] + d[j] * ERREICH_NAH for j in range(3)))
            if i not in lage:       # ein Klassifizierer je Körper (neu aufbauen je Punkt: 2/3 der Zeit, 10.11.2026)
                lage[i] = BRepClass3d_SolidClassifier(k)
            lage[i].Perform(q, 1e-3)
            if lage[i].State() == TopAbs_IN:
                return False
        if i not in schnitt:
            schnitt[i] = IntCurvesFace_ShapeIntersector()
            schnitt[i].Load(k, 1e-3)
        x = schnitt[i]
        x.PerformNearest(lin, ERREICH_NAH if eigen else ERREICH_START, ERREICH_WEG)
        return not (x.IsDone() and x.NbPnt() > 0)

    richtungen = _kugel_richtungen()
    for k_ in naehte:
        if stand is not None:
            stand["erreich_strahlen"] = zaehler[0]
        if zaehler[0] >= strahlen:
            if stand is not None:
                stand["erreichbar_vollstaendig"] = False
            return
        punkte = _naht_punkte(k_.get("linien"))
        if not punkte:
            continue
        frei_je, seiten = [], []
        eigen = {nummer[n] for n in k_.get("teile") or () if n in nummer}
        for p in punkte:
            nah_ = Bnd_Box()
            nah_.Update(*[v - ERREICH_WEG for v in p], *[v + ERREICH_WEG for v in p])
            nahe = [i for i, (_, b) in enumerate(koerper_) if not b.IsOut(nah_)]
            offen = [d for d in richtungen if all(frei(i, p, d, i in eigen) for i in nahe)]
            frei_je.append(len(offen))
            if offen:
                seiten.append([s for s, u in SEITEN if any(sum(a * c for a, c in zip(d, u)) >= ERREICH_SEITE
                                                            for d in offen)])
        n_frei = sum(1 for f in frei_je if f)
        if not n_frei:
            stufe = "nicht erreichbar"
        elif n_frei < len(frei_je):
            stufe = "schlecht"
        elif min(frei_je) < ERREICH_GUT:
            stufe = "eingeschränkt"
        else:
            stufe = "gut"
        k_["zugang"] = stufe
        k_["erreichbar"] = round(n_frei / len(frei_je), 2)
        k_["seiten"] = seiten


def _ohne_naht(teile, koerper, naehte):
    """Körpernummern einer Baugruppe (ab zwei Körpern), die mit keinem anderen Körper einen Nahtkandidaten haben
    (Patrick 26.10.2026: lose Teile sofort sehen, z. B. Spalt größer als NAHT_SPALT); [] bei Einzelteilen."""
    nummern = [t.koerper for t, (art, k) in zip(teile, koerper) if art != "Flächenmodell offen" and t.koerper
               and t.profilform != VERBUNDKERN]
    if len(nummern) < 2:
        return []
    mit = {k for n in naehte for k in n.get("teile") or ()}
    return [k for k in nummern if k not in mit]


def _stoss(st, ende, auf, mitte, rahmen=None):
    """Rohrende an Rohrwand (Stecker an Aufnahme, für Steckverbindungen, STEP-JSON 1.18): {stecker, ende ('a'/'b'),
    aufnahme (Körpernummern), z (Mitte des Kontakts auf der Aufnahme ab Ende A), seite ('0°', '90°', … der Aufnahme,
    Kastenprofil) bzw. winkel (Umfangswinkel, Rundrohr), achswinkel (90 = senkrecht)} oder None (kein Rohr)."""
    if not (_ist_rohr(st) and _ist_rohr(auf)) or not auf.achse_global or not st.achse_global or not auf.laenge:
        return None
    r = auf._rahmen if getattr(auf, "_rahmen", None) is not None else (rahmen(auf) if rahmen else None)
    if r is None:
        return None
    tr = gp_Trsf()
    tr.SetTransformation(_rohr_ax3(auf))
    q = gp_Pnt(*mitte).Transformed(tr)
    if not -1 <= q.Z() <= auf.laenge + 1:
        return None
    theta = r["abw"].theta(q.X(), q.Y())
    cos = min(1.0, abs(sum(x * y for x, y in zip(st.achse_global, auf.achse_global))))
    out = dict(stecker=st.koerper, ende=ende.lower(), aufnahme=auf.koerper, z=round(q.Z(), 1),
               achswinkel=round(math.degrees(math.acos(cos)), 1))
    if r["kasten"]:
        out["seite"] = f"{round(theta / 90) % 4 * 90}°"
    else:
        out["winkel"] = round(theta % 360, 1)
    return out


NETZ_ARTEN = {"A": "Außenwand", "I": "Innenwand", "EA": "Anfangsschnitt", "EB": "Endschnitt", "K": "Innenkontur",
              "G": "Gravur", "AN": "Anbauteil", "GA": "Gravur Anbauteil"}


FLAECHEN_ARTEN = ((GeomAbs_Plane, "Ebene"), (GeomAbs_Cylinder, "Zylinder"), (GeomAbs_Cone, "Kegel"),
                  (GeomAbs_Torus, "Torus"))


def flaechen_eintrag(face):
    """Flächenkatalog (Messplan M3, 19.11.2026): exakte, lageunabhängige Werte einer STEP-Fläche für die Messung im
    Programm: a = Art (Ebene, Zylinder, Kegel, Kugel, Torus, Freiform), f = Flächeninhalt [mm²], r = Radius
    (Zylinder, Kugel; Kegel: Radius am Bezugskreis; Torus: großer Radius), r2 = kleiner Radius (Torus), w = halber
    Öffnungswinkel [°] (Kegel). Lageunabhängig, damit Drehen und Verschieben des Netzes nichts daran ändern."""
    try:
        from OCP.GeomAbs import GeomAbs_Sphere
        s = BRepAdaptor_Surface(face)
        typ = s.GetType()
        e = dict(a="Freiform", f=round(abs(_flaeche(face)), 3))
        if typ == GeomAbs_Sphere:
            e.update(a="Kugel", r=round(s.Sphere().Radius(), 4))
        for g, name in FLAECHEN_ARTEN:
            if typ == g:
                e["a"] = name
        if typ == GeomAbs_Cylinder:
            e["r"] = round(s.Cylinder().Radius(), 4)
        elif typ == GeomAbs_Cone:
            k = s.Cone()
            e.update(r=round(k.RefRadius(), 4), w=round(math.degrees(abs(k.SemiAngle())), 4))
        elif typ == GeomAbs_Torus:
            t = s.Torus()
            e.update(r=round(t.MajorRadius(), 4), r2=round(t.MinorRadius(), 4))
        return e
    except Exception:  # Katalog ist Zusatz: ohne Werte misst das Programm am Netz
        return dict(a="Freiform")


# Schnellimport (Patrick 24.11.2026 „Schneidweg & Zusatzarbeiten ohne editierbare 3D-Geometrie“): nur die Linienzüge
# der Schnittkonturen (Gegenprobe, Lage), keine Dreiecke und kein Flächenkatalog für 3D-Ansicht und 3D-Editor.
# Die Messwerte sind dieselben (das Netz ist reine Ausgabe), Schalter --netze-linien bzw. einst["netz_linien"].
NUR_LINIEN = False


class _KonturListe(list):
    """Liste der Konturen eines Teils, die sich merkt, aus welchen Kanten jede Kontur stammt (STEP-Viewer 24.11.2026):
    daraus bekommt jeder Linienzug im Netz die Nummer seiner Kontur in konturen_liste (netz['lk']). Nur für die
    Anzeige; die Messwerte ändern sich dadurch nicht."""

    def __init__(self):
        super().__init__()
        self.aktuell = ()
        self.kanten = {}

    def append(self, d):
        super().append(d)
        self.kanten[id(d)] = list(self.aktuell or ())


def linien_kennung(konturen_liste, liste, enden):
    """Kennung je Kante: Nummer der Kontur in konturen_liste (Ende A = 0, Ende B = 1, danach wie sortiert). Ergebnis:
    Funktion Kante -> Nummer oder None (Kante gehört zu keiner Kontur)."""
    tabelle = {}
    for nr, d in enumerate(konturen_liste):
        if nr < 2 and d.get("art") in ("Ende A", "Ende B"):
            kanten = enden["EA" if d["art"] == "Ende A" else "EB"][2]
        else:
            kanten = getattr(liste, "kanten", {}).get(id(d)) or ()
        for e in kanten:
            tabelle.setdefault(hash(e), []).append((e, nr))

    def kennung(e):
        return next((nr for k, nr in tabelle.get(hash(e), ()) if k.IsSame(e)), None)
    return kennung


def netz_abweichung(groesse, fein=None):
    """Sehnenabweichung [mm] und Winkel [rad] des 3D-Netzes und seiner Linienzüge für ein Teil der Größe groesse
    (Experte: feiner). Der Kantenkatalog (step_kantenkatalog) prüft immer mit fein=False, damit seine Werte nicht von
    der Analysestufe abhängen (Messwerte gleich); bei Experte ist die Anzeige feiner, also höchstens genauer."""
    abw = min(0.5, max(0.02, (groesse or 40) / 250))
    winkel = 0.35
    if NETZ_FEIN if fein is None else fein:           # Analysestufe Experte: nur die Anzeige wird feiner
        abw, winkel = abw / NETZ_FEIN_TEILER, NETZ_FEIN_WINKEL
    return abw, winkel


def kanten_katalog(t, kanten_info, faces, art, kennung, zmin, netz):
    """Kantenkatalog des Rohrs (step_kantenkatalog, NexTube-Recherche 30.11.2026, Paket K1) in t.kanten; mit
    KANTEN_DETAIL und Netz die Kanten mit Linienzug in t.netz["ka"] (Ebene „Alle Kanten“ im STEP-Viewer). Ändert keinen
    Messwert; ein Fehler hier stört die Messung nie. Ohne Zeitangabe, damit zwei Messungen gleich bleiben."""
    try:
        import step_kantenkatalog
        abw, winkel = netz_abweichung(max(t.abm_a or 0.0, t.abm_b or 0.0), fein=False)
        t.kanten, detail = step_kantenkatalog.katalog(kanten_info, faces, art, kennung, abw, winkel,
                                                      detail=bool(KANTEN_DETAIL and netz), zmin=zmin)
        t._kanten_detail = detail
    except Exception as e_:  # noqa: BLE001 – Prüfung darf die Messung nie stören
        t.kanten = dict(kanten=len(kanten_info), mit_datensatz=0, abdeckung=0.0,
                        ausnahmen=[f"Katalog nicht gerechnet: {type(e_).__name__}"])
        t._kanten_detail = None


# Geometrie-Katalog G1 (15.12.2026): genaue Konturlinien für die Anzeige in netz["lg"] = {Art: {"<Nr. in l[Art]>":
# Linienzug}}, nur für Linienzüge, deren Netz-Stützpunkte mehr als step_kantenkatalog.LINIE_GENAU_MM neben der exakten
# Kante liegen; Koordinaten auf 0,001 mm. netz["l"] (Schneidfolge, Abwicklung, DXF) bleibt unverändert.
GENAUE_LINIEN = True


def _genaue_linie(genau, art_, nr, c, us, zmin):
    """Genauen Linienzug zu netz["l"][art_][nr] in genau eintragen, wenn der Netz-Linienzug zu grob ist. Ein Fehler hier
    lässt die Anzeige bei der Netz-Linie (gemeldet über den Kantenkatalog), die Messung bleibt unberührt."""
    import step_kantenkatalog
    try:
        gu, _, netz_max = step_kantenkatalog.genaue_parameter(c, us)
    except Exception:  # noqa: BLE001 – Anzeige: dann die Netz-Linie (Kantenkatalog zeigt deren Abweichung)
        return
    if netz_max + 2 * step_kantenkatalog.RUNDUNG_NETZ <= step_kantenkatalog.LINIE_GENAU_MM:
        return          # Netz-Linie samt zweimaliger Rundung auf 0,01 mm (Netz, nach_bezug_drehen) genau genug
    zug = []
    for u in gu:
        q = c.Value(u)
        zug += [round(q.X(), 3), round(q.Y(), 3), round(q.Z() - zmin, 3)]
    genau.setdefault(art_, {})[str(nr)] = zug


def dreiecksnetz(lok, faces, art_flaeche, konturen, zmin, groesse, kennung=None, voll=False):
    """Dreiecksnetz des Teils (lokal, Rohrachse = Z, Z ab 0) mit der Art je Fläche und den Schnittkonturen auf der
    Außenhaut als Linienzüge. Koordinaten auf 0,01 mm gerundet. kennung(Kante) -> Nummer der Kontur in
    konturen_liste: dazu lk = {Art: [Nummer je Linienzug, -1 = keine]} (STEP-Viewer). Mit NUR_LINIEN (Schnellimport)
    nur die Linienzüge (p, t, tf und fk leer, "nur_linien": True), außer voll (Bleche: die 3D-Gegenprobe der
    Kantteile vergleicht die Faltung mit den Dreiecken und entscheidet damit über den Prüfstatus)."""
    nur_linien = NUR_LINIEN and not voll
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopAbs import TopAbs_REVERSED
    import step_kantenkatalog
    abw, winkel = netz_abweichung(groesse)
    if not nur_linien:
        BRepMesh_IncrementalMesh(lok, abw, False, winkel, True)
    punkte, dreiecke, katalog, zu_flaeche = [], {}, [], {}
    for i in range(1, 0 if nur_linien else faces.Extent() + 1):
        f = TopoDS.Face(faces.FindKey(i))
        ort = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(f, ort)
        if tri is None:
            continue
        tr = ort.Transformation()
        basis = len(punkte) // 3
        for j in range(1, tri.NbNodes() + 1):
            q = tri.Node(j).Transformed(tr)
            punkte += [round(q.X(), 2), round(q.Y(), 2), round(q.Z() - zmin, 2)]
        umdrehen = f.Orientation() == TopAbs_REVERSED
        art_ = art_flaeche.get(i, "K")
        liste = dreiecke.setdefault(art_, [])
        nr = len(katalog)
        katalog.append(flaechen_eintrag(f))
        zu_flaeche.setdefault(art_, []).extend([nr] * tri.NbTriangles())
        for j in range(1, tri.NbTriangles() + 1):
            a, b, c = tri.Triangle(j).Get()
            liste += [basis + a - 1, basis + c - 1, basis + b - 1] if umdrehen else \
                [basis + a - 1, basis + b - 1, basis + c - 1]
    linien, lk, genau = {}, {}, {}
    for art_, kanten in konturen:
        for e in kanten:
            if kennung is not None:     # Kontur je Linienzug (STEP-Viewer): Nummer in konturen_liste oder -1
                nr = kennung(e)
                lk.setdefault(art_, []).append(-1 if nr is None else nr)
            c, us = step_kantenkatalog.linien_parameter(e, abw)
            zug = []
            for u in us:
                q = c.Value(u)
                zug += [round(q.X(), 2), round(q.Y(), 2), round(q.Z() - zmin, 2)]
            linien.setdefault(art_, []).append(zug)
            if GENAUE_LINIEN:
                _genaue_linie(genau, art_, len(linien[art_]) - 1, c, us, zmin)
    out = dict(p=punkte, t=dreiecke, l=linien, tf=zu_flaeche, fk=katalog)
    if genau:
        out["lg"] = genau
    if kennung is not None:
        out["lk"] = lk
    if nur_linien:
        out["nur_linien"] = True
    return out


def gewinde_vorschlag(bohrungen, tabelle=None, tol=0.05, d1_tol=0.02):
    """Ordnet Bohrungsdurchmesser einem Kernloch zu. Ergebnis z. B. '4xM6' (so in Angebot AG übernehmbar). Nur Vorschlag.
    Kern-Ø D1 nur ± d1_tol (Gewindeerkennung G1, 18.12.2026: Ø6,6 ist Durchgang M6, nicht D1 von M8 = 6,647)."""
    tabelle = tabelle or KERNLOCH
    out = []
    for d, n in bohrungen.items():
        for gew, kern in tabelle:
            if abs(d - kern) <= tol or abs(d - GEWINDE_NENN.get(int(gew[1:]) if gew[1:].isdigit() else 0, -9)) <= d1_tol:
                out.append(f"{n}x{gew}")       # Kernloch nach DIN 336 oder Kern-Ø D1 (CAD-Modell)
                break
    return "; ".join(out)


# Vorgabe Konturklassen, wenn in den Maschinen-Stammdaten nichts eingetragen ist
KLEIN_BIS, MITTEL_BIS = 10.0, 50.0


def konturklassen(innen_liste, klein_bis=KLEIN_BIS, mittel_bis=MITTEL_BIS):
    """Teilt Innenkonturen nach Größe (größtes Hüllmaß) ein: klein ≤ klein_bis < mittel ≤ mittel_bis < groß.
    Ergebnis: {'klein': (Anzahl, Länge), 'mittel': ..., 'gross': ...}"""
    out = {"klein": [0, 0.0], "mittel": [0, 0.0], "gross": [0, 0.0]}
    for groesse, laenge in innen_liste:
        groesse = round(groesse, 2)  # Ø10 genau auf der Grenze zählt als klein
        k = "klein" if groesse <= klein_bis else "mittel" if groesse <= mittel_bis else "gross"
        out[k][0] += 1
        out[k][1] += laenge
    return {k: tuple(v) for k, v in out.items()}


def bohrungen_text(bohrungen):
    return "; ".join(f"{n}xØ{f'{d:g}'.replace('.', ',')}" for d, n in bohrungen.items())


def _rohnetz(t, shape):
    """Nicht messbares Teil: Dreiecksnetz des Körpers unverändert in Dateilage (Art 'N'), damit die 3D-Ansicht zeigt,
    welches Teil fehlt und wo es in der Baugruppe sitzt. Lage = Dateikoordinaten (Ursprung, Z, X)."""
    try:
        faces = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(shape, TopAbs_FACE, faces)
        if not faces.Extent():
            return
        groesse = math.sqrt(sum(x * x for x in t.huelle)) if t.huelle else 0.0
        # immer frisch vernetzen: ein Netz aus einem früheren Schritt (anderer Körper derselben Form, andere
        # Feinheit) gäbe je nach Reihenfolge andere Dreiecke (verteilte Messung ≠ ein Prozess, 01.12.2026)
        from OCP.BRepTools import BRepTools
        BRepTools.Clean_s(shape)
        t.netz = dreiecksnetz(shape, faces, {i: "N" for i in range(1, faces.Extent() + 1)}, [], 0.0,
                              max(10.0, groesse / 20))
        t.netz["lage"] = [0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0]
    except Exception:  # 3D-Ansicht darf die Messung nie verhindern
        t.netz = None


VERBUNDKERN = "Verbundkern"


def _in_kammer(t, kern):
    """Liegt der Körper kern ganz im Hüllprisma des Hohlprofils t (alle Eckpunkte höchstens halbe Diagonale des
    Querschnitts von der Rohrachse und zwischen den Enden)? Zwei gekreuzte Streben gleicher Hülle (Rahmengestell
    23.10.2026: Schwerpunkt der einen im Hohlraum der anderen) sind so kein Verbundprofil."""
    if not t.achse_global or not t.ende_a_global:
        return True
    a, o = gp_Vec(*t.achse_global), gp_Pnt(*t.ende_a_global)
    r = math.hypot(t.abm_a, t.abm_b or t.abm_a) / 2 + 0.1
    for v in _liste(kern, TopAbs_VERTEX):
        w = gp_Vec(o, BRep_Tool.Pnt_s(TopoDS.Vertex(v)))
        z = w.Dot(a)
        if z < -0.1 or z > t.laenge + 0.1 or w.Crossed(a).Magnitude() > r:
            return False
    return True


def _boxen_deckungsgleich(b1, b2, anteil=0.9):
    """True, wenn der kleinere von zwei Hüllquadern zu mindestens `anteil` je Richtung im größeren liegt (dasselbe
    Rohr zweimal an einer Stelle). Rahmenecken, Stöße oder Kreuzungen (Rohre quer zueinander) zählen nicht."""
    def ausdehnung(b):
        return [b.CornerMax().Coord(n) - b.CornerMin().Coord(n) for n in (1, 2, 3)]

    def inhalt(b):
        a = ausdehnung(b)
        return a[0] * a[1] * a[2]
    klein, gross = (b1, b2) if inhalt(b1) <= inhalt(b2) else (b2, b1)
    for n, d in zip((1, 2, 3), ausdehnung(klein)):
        ueber = min(klein.CornerMax().Coord(n), gross.CornerMax().Coord(n)) - \
            max(klein.CornerMin().Coord(n), gross.CornerMin().Coord(n))
        if ueber < anteil * d - 0.01:
            return False
    return True


def _verbund_pruefen(teile, koerper):
    """Verbundprofil (Patrick 22.10.2026, F6 a: nur melden): ein Körper, der ganz in der Kammer eines Hohlprofils
    liegt (Kern aus Kunststoff, Dämmung o. ä.), wird nicht als eigenes Teil übernommen (Profilform 'Verbundkern'),
    das Hohlprofil bekommt einen Hinweis und damit den Prüfstatus 'prüfen'."""
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_OUT
    if len(teile) < 2:
        return
    boxen = []
    for _, k in koerper:
        b = Bnd_Box()
        BRepBndLib.Add_s(k, b)
        boxen.append(b)
    for i, (t, (_, k)) in enumerate(zip(teile, koerper)):
        if not t.kammern:
            continue
        bi = boxen[i]
        for j, (u, (art_j, kj)) in enumerate(zip(teile, koerper)):
            if art_j == "Flächenmodell offen":
                continue    # Fläche ohne Volumen (z. B. Gewindedarstellung in einer Bohrung) ist kein Kern (11.12.2026)
            bj = boxen[j]
            if abs((u.volumen or 0) - (t.volumen or 0)) <= 1e-6 * max(t.volumen or 0, 1.0):
                continue    # gleiches Volumen: deckungsgleiche Kopie (doppelt eingefügt), kein Kern (step_qualitaet)
            if u.kammern and abs((u.abm_a or 0) - (t.abm_a or 0)) <= 0.1 and \
                    abs((u.abm_b or u.abm_a or 0) - (t.abm_b or t.abm_a or 0)) <= 0.1:
                # selbst Hohlprofil mit gleichem Querschnitt: zweites Rohr an derselben Stelle (z. B. Variante links/
                # rechts übereinander, Konturen verschieden), passt nie in die Kammer (Supportpaket 17.12.2026,
                # 2501590-10-40Z: RE 40x15x2 als „Verbundkern“, Patrick: Rechteckrohr)
                if j > i and _boxen_deckungsgleich(bi, bj):
                    u.hinweise.append(f"Liegt an derselben Stelle wie Körper {t.koerper} (gleiches Profil, andere "
                                      "Konturen): zwei Teile übereinander, Anzahl prüfen")
                continue
            if i == j or u.verbund or bj.IsOut(bi) or not all(
                    bi.CornerMin().Coord(n) - 0.01 <= bj.CornerMin().Coord(n) and
                    bj.CornerMax().Coord(n) <= bi.CornerMax().Coord(n) + 0.01 for n in (1, 2, 3)):
                continue
            p = GProp_GProps()
            BRepGProp.VolumeProperties_s(kj, p)
            c = BRepClass3d_SolidClassifier(k, p.CentreOfMass(), 1e-6)
            if c.State() != TopAbs_OUT or not _in_kammer(t, kj):
                continue
            u.verbund = f"Kern in der Kammer von Körper {t.koerper}"
            u.profilform, u.bauteiltyp = VERBUNDKERN, ""
            u.hinweise.append(f"Verbundkern (z. B. Kunststoff) in Körper {t.koerper}: nicht übernommen")
            t.verbund = (t.verbund + ", " if t.verbund else "") + f"Kern Körper {u.koerper}"
            t.hinweise.append(f"Verbundprofil: Kern (Körper {u.koerper}) in der Kammer, nur gemeldet – Schneiddaten "
                              "und Kalkulation prüfen")


# Einstellungen des Programms für die Messung (STEP-Import.exe --flach-laenge/--gekantet-anteil), Vorgaben wie oben
EINSTELLBAR = {"flach_laenge": "FLACHSTAHL_LAENGE", "gekantet_anteil": "GEKANTET_ANTEIL", "naht_spalt": "NAHT_SPALT",
               "null_aufmass": "NULL_AUFMASS"}


NORMTEILE_VOLL = False      # True: auch Normteile laut Name voll messen (--normteile-voll: eingebaute Erkennung aus)
STEGE = None    # größeres Profil gleicher Form („Form|A|B|Wand“): Winkel/U als virtuelles Bauteil (step_schenkel)
VIRTUELL = None     # Ordner für die virtuellen Bauteile als STEP (virtuell_ablegen) oder None
# Analysestufe Experte (STEP-Viewer 24.11.2026, --netze-fein): Anzeigenetz und Linienzüge feiner (Abweichung /4,
# Winkel 0,2 statt 0,35 rad). Nur das Netz der 3D-Ansicht; alle Messwerte bleiben gleich.
NETZ_FEIN = False
NETZ_FEIN_TEILER, NETZ_FEIN_WINKEL = 4.0, 0.2
# STEP-Viewer (--netze-kanten, Paket K4 der NexTube-Recherche 30.11.2026): jede Kante des Rohrs mit Datensatz und
# Linienzug in netz["ka"] (Ebene „Alle Kanten“). Nur der Viewer fragt danach; Messwerte gleich.
KANTEN_DETAIL = False


def einstellen(werte):
    """Grenzwerte der Erkennung aus den Einstellungen setzen ({Name aus EINSTELLBAR: Wert}, None = Vorgabe), das
    größere Profil für Winkel/U mit Stegen (Schlüssel stege, step_schenkel) und den Ordner für die virtuellen Bauteile
    als STEP (Schlüssel virtuell, virtuell_ablegen)."""
    global STEGE, VIRTUELL, NORMTEILE_VOLL, NETZ_FEIN, NUR_LINIEN, ENDE_A, KANTEN_DETAIL
    STEGE = (werte or {}).get("stege") or None
    ENDE_A = (werte or {}).get("ende_a") if (werte or {}).get("ende_a") in ENDE_A_MODI else ENDE_A_START
    NETZ_FEIN = bool((werte or {}).get("netz_fein"))
    KANTEN_DETAIL = bool((werte or {}).get("netz_kanten"))
    NUR_LINIEN = bool((werte or {}).get("netz_linien"))
    NORMTEILE_VOLL = bool((werte or {}).get("normteile_voll"))
    VIRTUELL = (werte or {}).get("virtuell") or None
    import step_abwicklungskern
    step_abwicklungskern.modus_setzen((werte or {}).get("abwicklungskern") or step_abwicklungskern.MODUS_START)
    sp = (werte or {}).get("abwicklungskern_stichprobe")
    step_abwicklungskern.stichprobe_setzen(step_abwicklungskern.STICHPROBE_START if sp is None else sp)
    vorgabe = {"flach_laenge": 3.0, "gekantet_anteil": 0.85, "naht_spalt": 3.0, "null_aufmass": 0.1}
    for name, glob in EINSTELLBAR.items():
        v = (werte or {}).get(name)
        globals()[glob] = float(v) if v is not None else vorgabe[name]


@dataclass
class Gelesen:
    """Eine gelesene STEP-Datei: Körper wie lies_step_info, Name (Dateiname ohne Endung) und gleiche Körper
    (_instanzen: {Körpernummer: (Nummer des Vorbilds, Verschiebung)}), die nur einmal gemessen werden."""
    name: str
    koerper: list
    info: dict
    gleich: dict
    gedreht: dict = field(default_factory=dict)     # {Nummer: (Nummer des Vorbilds, Lage relativ)}, siehe _gedrehte


def datei_lesen(pfad, name=None):
    """STEP-Datei lesen (lies_step_info) und gleiche Körper suchen. Wirft ValueError, wenn sie nicht lesbar ist."""
    import os
    import step_lesecache       # CAD-Kern 3.0: gelesene und geheilte Körper merken (Einlesen ist fast nur Heilung)
    einzeln = os.environ.get("STEP_MESSEN_EINZELN")         # nur für Tests: jeden Körper selbst messen
    if not einzeln:
        gemerkt = step_lesecache.laden(pfad)
        if gemerkt is not None:
            koerper, info, gleich, gedreht = gemerkt
            _kopf(pfad, info)       # immer neu (billig, folgt Änderungen an step_qualitaet ohne LESER_STAND)
            return Gelesen(name or _Path(pfad).stem, koerper, info, gleich, gedreht)
    koerper, info = lies_step_info(pfad)
    _kopf(pfad, info)
    if einzeln:
        return Gelesen(name or _Path(pfad).stem, koerper, info, {})
    uhr = time.monotonic()
    gleich = _instanzen(koerper)
    gedreht = _gedrehte(koerper, gleich)
    info.setdefault("phasen", {}).update(kopien_s=time.monotonic() - uhr, verschoben=len(gleich), gedreht=len(gedreht))
    if step_lesecache.merken(pfad, koerper, info, gleich, gedreht):
        # gleich die gemerkten Körper messen: erstes und jedes weitere Lesen (und alle Messprozesse) rechnen dann mit
        # derselben Form bis aufs letzte Bit (step_lesecache, Abschnitt „Bitgleichheit“)
        gemerkt = step_lesecache.laden(pfad)
        if gemerkt is not None:
            phasen = dict(info.get("phasen") or {}, lesecache_s=gemerkt[1]["phasen"]["lesecache_s"])
            koerper, info = gemerkt[0], dict(gemerkt[1], phasen=phasen)
    return Gelesen(name or _Path(pfad).stem, koerper, info, gleich, gedreht)


def _kopf(pfad, info):
    """Kopfangaben und Prüfwerte des Original-CAD (step_qualitaet, 24.11.2026) in info eintragen."""
    uhr = time.monotonic()
    import step_qualitaet
    info["kopf"] = step_qualitaet.datei_kopf(pfad, info.get("einheit"))
    info.setdefault("phasen", {})["kopf_s"] = time.monotonic() - uhr


def _instanzen(koerper):
    """Körper, die nur verschobene Kopien eines früheren sind (dieselbe Geometrie im CAD, z. B. 8 gleiche Stützen
    einer Baugruppe): {Nummer: (Nummer des Vorbilds, Verschiebung (x, y, z))}. Gedrehte oder gespiegelte Kopien
    werden einzeln gemessen, weil die Messung Ende A und die Lage der Konturen nach der Lage im Raum wählt."""
    gleich, vorbilder = {}, {}
    for nr, (art, k) in enumerate(koerper, start=1):
        if art != "Volumenkörper":
            continue
        fach = vorbilder.setdefault(_teilform(k), [])
        for vnr, vk in fach:
            if not k.IsPartner(vk):
                continue
            rel = k.Location().Transformation().Multiplied(vk.Location().Transformation().Inverted())
            m = rel.HVectorialPart()
            if abs(rel.ScaleFactor() - 1) < 1e-12 and all(abs(m.Value(a, b) - (a == b)) < 1e-12
                                                          for a in (1, 2, 3) for b in (1, 2, 3)):
                v = rel.TranslationPart()
                gleich[nr] = (vnr, (v.X(), v.Y(), v.Z()))
                break
        else:
            fach.append((nr, k))
    return gleich


def _teilform(k):
    """Fach für die Kopiensuche (CAD-Kern 3.0): Streuwert der gemeinsamen Geometrie (TShape, ohne Lage und
    Orientierung). Nur Körper im selben Fach können Partner sein (IsPartner prüft danach wie bisher); bisher wurde
    jeder Körper mit jedem früheren verglichen (n² Vergleiche, 10.000 Körper ≈ 50 Mio. Aufrufe)."""
    return hash(k.Located(TopLoc_Location()))


GEDREHT_UEBERNEHMEN = ("Blech", "Blech gekantet", "Drehteil", "Frästeil")


def _gedrehte(koerper, gleich):
    """Körper, die gedrehte Kopien eines früheren sind (dieselbe Geometrie im CAD, anders eingebaut, z. B. 173
    Schrauben im Pizzaofen, Patrick 06.11.2026): {Nummer: (Nummer des Vorbilds, Lage relativ zum Vorbild als
    12 Zahlen: Zeilen der Drehung mit Verschiebung)}. Ohne verschobene Kopien (gleich) und ohne Spiegelungen.
    Bleche, Kantteile, Dreh- und Frästeile (GEDREHT_UEBERNEHMEN) übernehmen die Messung des Vorbilds (uebertragbar);
    Rohre und Profile werden weiter selbst gemessen (Ende A und Konturen nach der Lage im Raum)."""
    out, vorbilder = {}, {}
    for nr, (art, k) in enumerate(koerper, start=1):
        if art != "Volumenkörper" or nr in gleich:
            continue
        fach = vorbilder.setdefault(_teilform(k), [])
        for vnr, vk in fach:
            if not k.IsPartner(vk):
                continue
            rel = k.Location().Transformation().Multiplied(vk.Location().Transformation().Inverted())
            if abs(rel.ScaleFactor() - 1) > 1e-12 or rel.IsNegative():
                break
            m, v = rel.HVectorialPart(), rel.TranslationPart()
            zeilen = [[m.Value(a, b) for b in (1, 2, 3)] for a in (1, 2, 3)]
            if any(abs(sum(zeilen[a][c] * zeilen[b][c] for c in range(3)) - (a == b)) > 1e-9
                   for a in range(3) for b in range(3)):
                break
            out[nr] = (vnr, tuple(zeilen[0] + [v.X()] + zeilen[1] + [v.Y()] + zeilen[2] + [v.Z()]))
            break
        else:
            fach.append((nr, k))
    return out


def uebertragbar(t):
    """Darf eine gedrehte Kopie die Messung dieses Teils übernehmen (siehe _gedrehte)?"""
    return (t is not None and t.profilform in GEDREHT_UEBERNEHMEN and t.biegerohr is None and t.knick_schenkel is None
            and t.geschlossen is None)


VEREINFACHT_FLAECHEN_MAX = 3000     # mehr Flächen: auch vereinfacht nicht messen (das Auswerten der Flächen dauert)


def _zeitlimit_vereinfacht(solid, datei, koerper, grund):
    """Körper über dem Zeitlimit vereinfacht messen (Vorschlag M4, Patrick 07.11.2026): nur Hüllmaß, Volumen und
    Flächen, als Frästeil (Zukaufteil, Rohling = Hüllquader) angenommen, gelb mit Hinweis. Ohne Ergebnis None (dann wie
    bisher nicht gemessen)."""
    try:
        import step_drehfraes as df
        n = 0
        ex = TopExp_Explorer(solid, TopAbs_FACE)
        while ex.More():
            n += 1
            if n > VEREINFACHT_FLAECHEN_MAX:
                return None
            ex.Next()
        fl = df.flaechen(solid)
        info = df.fraesteil_von_hand(fl, df._huelle(solid))
        if info is None:
            return None
        info["merkmale"] = ["vereinfacht gemessen"]
        v = _volumen(solid)
        info["volumen"] = round(v, 1)
        info["fingerabdruck"] = df.fingerabdruck(info, fl)
        info["text"] = f"{df.FRAESTEIL} (vereinfacht gemessen)"
    except Exception:  # vereinfacht messen darf nie stören
        return None
    t = Teil(datei=datei, koerper=koerper)
    t.bauteiltyp = t.profilform = df.FRAESTEIL
    t.abm_a, t.abm_b, t.laenge = info["breite"], info["hoehe"], info["laenge"]
    t.volumen, t.drehfraes = v, info
    t.sicherheit.update(profil="unsicher", laenge="sicher", wandstaerke="sicher", konturen="nicht ausgewertet")
    t.hinweise.append(f"vereinfacht gemessen ({grund}): nur Hüllmaß und Volumen, als Frästeil (Zukauf) angenommen "
                      "– Art prüfen")
    t.art_grund, t.art_regel = info["text"], "Dreh-/Frästeil"
    return t


ZEITLIMIT_ROHR_STELLEN = (0.25, 0.75, 0.5, 0.1, 0.9)     # Querschnitte längs der Achse (Anteil der Länge)


def _zeitlimit_achse(solid, dz, dx):
    """Rohrachse genauer als der gedrehte Hüllquader (der liegt bei Ausschnitten und Gravuren um Bruchteile eines Grads
    schief, der Querschnitt wäre dann zu groß): Richtung der längsten geraden Kante bzw. Achse der größten
    Zylinderfläche; quer dazu die Normale der größten ebenen Fläche. Ergebnis (dz, dx) als gp_Dir."""
    lang, achse = 0.0, None
    for e in _liste(solid, TopAbs_EDGE):
        c = BRepAdaptor_Curve(TopoDS.Edge(e))
        if c.GetType() == GeomAbs_Line:
            lg = c.Value(c.FirstParameter()).Distance(c.Value(c.LastParameter()))
            if lg > lang:
                lang, achse = lg, c.Line().Direction()
    eben, zyl = (0.0, None), (0.0, None)
    for f in _liste(solid, TopAbs_FACE):
        s = BRepAdaptor_Surface(TopoDS.Face(f))
        typ = s.GetType()
        if typ not in (GeomAbs_Plane, GeomAbs_Cylinder):
            continue
        p = GProp_GProps()
        BRepGProp.SurfaceProperties_s(f, p)
        if typ == GeomAbs_Plane and p.Mass() > eben[0]:
            eben = (p.Mass(), s.Plane().Axis().Direction())
        elif typ == GeomAbs_Cylinder and p.Mass() > zyl[0]:
            zyl = (p.Mass(), s.Cylinder().Axis().Direction())
    if zyl[1] is not None and zyl[0] > eben[0]:
        achse = zyl[1]              # Rundrohr: Achse des Mantels
    if achse is not None and abs(achse.Dot(dz)) > 0.99:
        dz = achse if achse.Dot(dz) > 0 else achse.Reversed()
    if eben[1] is not None and abs(eben[1].Dot(dz)) < 0.01:
        dx = eben[1]
    v = gp_Vec(dx.X(), dx.Y(), dx.Z()) - gp_Vec(dz.X(), dz.Y(), dz.Z()) * gp_Vec(dx.X(), dx.Y(), dx.Z()).Dot(
        gp_Vec(dz.X(), dz.Y(), dz.Z()))
    return dz, (gp_Dir(v) if v.Magnitude() > 1e-9 else dx)


def _zeitlimit_rohr(solid, datei, koerper, grund, fraes=None):
    """Körper über dem Zeitlimit, der ein Rohr ist (Patrick 17.11.2026: „Rohre mit Gravuren immer als Rohr erkennen,
    niemals als Frästeil, das wenn überhaupt nur als Option“): ein Querschnitt quer zur längsten Achse des gedrehten
    Hüllquaders mit genau einer Außen- und einer Innenkontur ergibt Rund-, Quadrat- oder Rechteckrohr mit Wandstärke
    und Länge; Konturen und Enden sind nicht gemessen (gelb, prüfen). fraes (vereinfachtes Frästeil) wird die
    Alternative. Kein Rohr erkennbar: None."""
    try:
        from OCP.Bnd import Bnd_OBB
        obb = Bnd_OBB()
        BRepBndLib.AddOBB_s(solid, obb, True, True, False)
        achsen = sorted(((2 * obb.XHSize(), obb.XDirection()), (2 * obb.YHSize(), obb.YDirection()),
                         (2 * obb.ZHSize(), obb.ZDirection())), key=lambda a: -a[0])
        (lg, dz), (_, dx) = achsen[0], achsen[1]
        if lg <= 0 or lg < 2 * achsen[1][0]:
            return None             # nicht lang genug für ein Rohr
        dz, dx = _zeitlimit_achse(solid, gp_Dir(dz.X(), dz.Y(), dz.Z()), gp_Dir(dx.X(), dx.Y(), dx.Z()))
        c = obb.Center()
        tr = gp_Trsf()
        tr.SetTransformation(gp_Ax3(gp_Pnt(c.X(), c.Y(), c.Z()), dz, dx))
        lokal = BRepBuilderAPI_Transform(solid, tr, True).Shape()
        bl = Bnd_Box()
        BRepBndLib.AddOptimal_s(lokal, bl, False, False)
        z0, lg = bl.CornerMin().Z(), bl.CornerMax().Z() - bl.CornerMin().Z()
        for f in ZEITLIMIT_ROHR_STELLEN:
            ws = _schnitt(lokal, z0 + f * lg)
            if len(ws) != 2 or not _innen_liegend(ws[1][1], ws[0][1]):
                continue
            (fa, wa, _, _), (fi, wi, _, _) = ws
            ba, bi = Bnd_Box(), Bnd_Box()
            BRepBndLib.AddOptimal_s(wa, ba, False, False)
            BRepBndLib.AddOptimal_s(wi, bi, False, False)
            a, b = ba.CornerMax().X() - ba.CornerMin().X(), ba.CornerMax().Y() - ba.CornerMin().Y()
            ia, ib = bi.CornerMax().X() - bi.CornerMin().X(), bi.CornerMax().Y() - bi.CornerMin().Y()
            s1, s2 = (a - ia) / 2, (b - ib) / 2
            if min(a, b, ia, ib, s1, s2) <= 0 or abs(s1 - s2) > max(0.2, 0.1 * min(s1, s2)):
                continue            # Wand nicht gleich dick: kein Regelrohr an dieser Stelle
            s = (s1 + s2) / 2
            if abs(a - b) < 0.5 and abs(fa - math.pi * a * b / 4) < 0.02 * fa:
                form, a_, b_ = "Rundrohr", (a + b) / 2, 0.0
            elif fa > 0.85 * a * b:
                form = "Quadratrohr" if abs(a - b) < 0.5 else "Rechteckrohr"
                a_, b_ = max(a, b), min(a, b)
            else:
                continue
            break
        else:
            return None
    except Exception:  # vereinfacht messen darf nie stören
        return None
    t = Teil(datei=datei, koerper=koerper)
    t.bauteiltyp, t.profilform = "Profil", form
    t.abm_a, t.abm_b, t.wandstaerke, t.laenge = round(a_, 2), round(b_, 2), round(s, 2), round(lg, 2)
    t.innen_a, t.innen_b = round(a_ - 2 * s, 2), (round(b_ - 2 * s, 2) if b_ else 0.0)
    t.flaeche, t.kammern = fa - fi, 1
    t.volumen = _volumen(solid)
    t.sicherheit.update(profil="wahrscheinlich", laenge="unsicher", wandstaerke="wahrscheinlich",
                        konturen="nicht ausgewertet")
    t.hinweise.append(f"vereinfacht gemessen ({grund}): als Rohr erkannt (Querschnitt), Länge = Hüllmaß; Konturen, "
                      "Gravur und Enden nicht gemessen – prüfen, ggf. STEP neu messen (Frästeil nur als Auswahl)")
    t.art_grund, t.art_regel = "Rohr vereinfacht gemessen (Zeitlimit)", "Rohr/Profil"
    t.alternative = fraes
    return t


LAGER_HUELLE = "Lager"      # Kategorie, die ohne runde Form nur per Hüllmaß übernommen wird (R2b)


def normersatz_von(solid, liste, name):
    """Eintrag aus info["normersatz"] (step_normersatz), wenn solid der Ersatzzylinder dieses Bauteils ist: gleicher
    Bauteilname, drei Flächen, Hülle Durchmesser × Durchmesser × Länge. Sonst None."""
    if not liste or not name:
        return None
    try:
        import step_drehfraes as df
        n = sum(1 for _ in _liste(solid, TopAbs_FACE))
        gr = sorted(df._huelle(solid)) if n == 3 else None
    except Exception:  # dann wie bisher
        return None
    for e in liste:
        if e.get("bauteil") != name or not gr:
            continue
        soll = sorted((e["durchmesser"], e["durchmesser"], e["laenge"]))
        if all(abs(a - b) <= 1e-6 * max(1.0, b) for a, b in zip(gr, soll)):
            return e
    return None


def normteil_laut_name(solid, datei, koerper, name, pfad="", ersatz=None):
    """Sicher erkannte Normteile werden nicht gemessen (Patrick 01.12.2026; Stufe 1 seit 21.11.2026 nur für runde
    Teile): nennt der Bauteilname eine bekannte Norm eines Verbindungselements (zukaufteile.NORMEN, z. B. DIN 933,
    DIN 125, ISO 4032 – keine Rohr-/Blechnorm) oder eine Lagerbezeichnung (6204 ZZ, UCFL204) und ist das Teil
    höchstens zukaufteile.KLEIN_BIS groß, ist es sicher ein Zukaufteil: nur Art und Hüllmaße als Dreh- bzw. Frästeil
    (Maße, Volumen, Netz bleiben), ohne Rohr-, Blech- und Konturmessung – auch Scheiben, Sicherungsringe und
    Lagerteile, die vorher voll gemessen wurden. Das Programm ordnet es wie bisher als sicheres Zukaufteil ein; ist
    die eingebaute Erkennung aus (--normteile-voll), wird es voll gemessen. Sonst None – dann wird wie bisher voll
    gemessen (unsichere Fälle nie hier).
    Formprüfung (A-2026-007 P1c, Freigabe E2, Befund B03): bei Kategorien runder Teile (Schraube, Stift, Scheibe,
    Lager …) muss der Körper als Normteil, Dreh- oder Rundteil erkennbar sein, sonst wird er voll gemessen; Ergebnis
    dann der Hinweis (Text) „… Form passt nicht …“ statt None (eine Platte „DIN 933 M8x20“ ist keine Schraube)."""
    from rohrlaser import zukaufteile
    if ersatz:      # Algorithmus 3.0: Gewindestange ohne Heilung als Zylinder gelesen (step_normersatz), jede Länge
        grund = (f"Gewindestange laut Bauteilname, Gewinde nicht gelesen: als Zylinder Ø{_mm(ersatz['durchmesser'])} "
                 f"× {_mm(ersatz['laenge'])} mm übernommen (schnelles Einlesen)")
        kat = zukaufteile.GEWINDE
    else:
        grund, kat = zukaufteile.sicher_laut_name(name or "", pfad)     # pfad: Baugruppe als Normteil (A-2026-007 P5)
    if not grund:
        return None
    try:
        import step_drehfraes as df
        gr = df._huelle(solid)
        if not gr or (max(gr) > zukaufteile.KLEIN_BIS and not ersatz):
            return None
        t = _normteil(solid, datei, koerper) or _gewindeteil(solid, datei, koerper) or \
            df.pruefen(solid, None, datei, koerper, erzwingen=True)
    except Exception:  # dann voll messen
        return None
    if t is None or t.bauteiltyp not in (df.DREHTEIL, df.FRAESTEIL):
        return None
    d = t.drehfraes or {}
    if t.bauteiltyp == df.FRAESTEIL and df.VON_HAND in (d.get("merkmale") or ()):
        # nicht als Dreh-/Frästeil erkannt (glatte Scheibe, Ring, Stift): ein runder Körper bleibt rund
        try:
            fl = df.flaechen(solid)
            rund = df.rundteil(fl)
        except Exception:  # dann die Hüllmaße des Quaders
            rund = None
        if rund is None and kat == LAGER_HUELLE:
            # Lager laut Name, aber nicht rund (Flanschgehäuse UCFL, Außenring mit Deckscheiben; Algorithmus 4.0 R2b,
            # Patrick 17.12.2026 „Ja, nur bis 150 mm“): nur die Hüllmaße als Frästeil statt voller Profilmessung
            # (bis zu 30 s je Kopie). Die Grenze KLEIN_BIS gilt oben schon; der Hinweis bleibt sichtbar (prüfen).
            t.hinweise.append(f"{grund}, {kat} nicht rund: {zukaufteile.NUR_HUELLE} "
                              f"(bis {zukaufteile.KLEIN_BIS:.0f} mm), prüfen")
        elif rund is None and kat in zukaufteile.FORM_RUND:
            return f"{grund}, aber {zukaufteile.FORM_PASST_NICHT} ({kat}: kein runder Körper) – voll gemessen, prüfen"
        if rund is not None:
            rund["volumen"] = d.get("volumen")
            rund["fingerabdruck"] = df.fingerabdruck(rund, fl)
            t.bauteiltyp = t.profilform = df.DREHTEIL
            t.abm_a, t.abm_b, t.laenge = rund["durchmesser"], rund["innen"], rund["laenge"]
            t.drehfraes = d = rund
            d["text"] = f"{d['art']} ({', '.join(d['merkmale'] + d['zusatz'])})"
    if df.VON_HAND in (d.get("merkmale") or ()):     # Art erkannt (ohne Vorgabe t), nicht von Hand gewählt
        d["merkmale"] = [x for x in d["merkmale"] if x != df.VON_HAND]
        d["text"] = f"{d['art']} ({', '.join(d['merkmale'] + d['zusatz'])})"
    t.sicherheit["konturen"] = "nicht ausgewertet"
    t.art_grund, t.art_regel = grund, "Normteil"
    # kein Hinweis (er machte das Teil gelb „prüfen“): der Grund steht in art_grund, die Einordnung im Programm
    return t


# Maße, die es in der Fertigung nicht gibt (Systemaudit 29.11.2026, ST-01; Plan goCAD-Abgleich 30.11.2026, Paket 1):
# eine Datei in falscher Einheit (60 × 40 mm in Metern gezeichnet = 60 m breit) wurde minutenlang gemessen und galt
# als „plausibel“. Beide Grenzen hängen nicht von der Lage im Raum ab und liegen weit über jedem echten Teil
# (12-m-Träger HEB 300: 1,8 · 10⁸ mm³, Blechtafel 3000 × 1500 × 20: 9 · 10⁷ mm³, längste Stange 15 m).
UNPLAUSIBEL_VOLUMEN = 1e10      # mm³ = 10 m³ Material (Stahl: 78 t)
UNPLAUSIBEL_DIAGONALE = 100000.0    # mm = 100 m Raumdiagonale der Hülle
UNPLAUSIBEL_HINWEIS = "Maße unplausibel"


def _mm_ganz(x):
    """Maß in mm mit Tausenderpunkt, ohne Nachkommastellen (1.825.500)."""
    return f"{x:,.0f}".replace(",", ".")


def masse_unplausibel(shape, art="Volumenkörper", einheit=""):
    """Text, wenn der Körper größer ist als alles, was gefertigt wird (falsche Einheit in der Datei), sonst "".
    Geprüft vor der Messung: Raumdiagonale der Hülle und Volumen (beides unabhängig von der Lage im Raum)."""
    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box, False)
    if box.IsVoid():
        return ""
    a, b = box.CornerMin(), box.CornerMax()
    h = (b.X() - a.X(), b.Y() - a.Y(), b.Z() - a.Z())
    diagonale = math.sqrt(sum(x * x for x in h))
    volumen = 0.0
    if diagonale <= UNPLAUSIBEL_DIAGONALE and art != "Flächenmodell offen":
        if h[0] * h[1] * h[2] <= UNPLAUSIBEL_VOLUMEN:       # die Hülle fasst das Volumen: Rechnung gespart
            return ""
        p = GProp_GProps()
        BRepGProp.VolumeProperties_s(shape, p)
        volumen = abs(p.Mass())
    if diagonale <= UNPLAUSIBEL_DIAGONALE and volumen <= UNPLAUSIBEL_VOLUMEN:
        return ""
    laut = f", Einheit laut Datei: {einheit}" if einheit else ""
    return (f"{UNPLAUSIBEL_HINWEIS}: Hülle {' × '.join(_mm_ganz(x) for x in sorted(h))} mm{laut} – nicht gemessen, "
            "Einheit der Datei prüfen und neu exportieren")


DOPPELFLAECHE_FLAECHEN = 4      # mehr Flächen: nicht geprüft (ein echter Körper hat Volumen)
DOPPELFLAECHE_HINWEIS = ("Doppelfläche ohne Volumen (deckungsgleiche Flächen, z. B. Rohrende in IGES), "
                         "nicht messbar")


def doppelflaeche(shape, art):
    """True, wenn ein genähter Körper aus wenigen deckungsgleichen Flächen besteht und kein Volumen hat. Die Bühler-
    IGES (01.12.2026) enthielt 96 Ringflächen an Rohrenden doppelt: zu einer geschlossenen Schale genäht, aber ohne
    Volumen; jede kostete 2-3 s Messung ohne Ergebnis. Solche Körper bleiben in der Liste, werden aber nicht
    gemessen."""
    if art != "aus Flächenmodell genäht" or not hasattr(shape, "ShapeType"):
        return False
    flaechen = _liste(shape, TopAbs_FACE)
    if not flaechen or len(flaechen) > DOPPELFLAECHE_FLAECHEN:
        return False
    p = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, p)
    return abs(p.Mass()) <= 1e-6 * max(_flaeche(shape), 1.0) ** 1.5


GEWINDEFLAECHE = "Gewindedarstellung"      # wie rohrlaser.step.GEWINDEFLAECHE
GEWINDE_LAENGE_MAX = 3.0                    # Gewindelänge höchstens so viel × Ø


def gewindeflaeche(shape):
    """Offene Fläche aus höchstens 4 Zylinderflächen gleicher Achse und gleichen Radius bis Ø60, höchstens
    GEWINDE_LAENGE_MAX × Ø lang (dargestelltes Gewinde in einer Mutter oder Bohrung): (Durchmesser, Länge längs der
    Achse) oder None. Ein langer Mantel (Außenfläche eines Rohrs als Flächenmodell) bleibt „nicht messbar“.
    Dazu höchstens 2 ebene Deckel quer zur Achse (Gewindegrund eines Sacklochgewindes; Creo schreibt kosmetische
    Gewinde so, Supportpaket 11.12.2026 L-0906-839-07-7: 13 × M5/M6 mit Deckel waren „nicht messbar“)."""
    try:
        flaechen = _liste(shape, TopAbs_FACE)
        if not flaechen or len(flaechen) > 6:
            return None
        zyl, deckel = [], []
        for f in flaechen:
            z = _zylinder(f)
            if z is not None:
                zyl.append(z)
                continue
            e = _ebene(f)
            if e is None:
                return None
            deckel.append(e)
        if not zyl or len(zyl) > 4 or len(deckel) > 2 or not gleiche_achse(zyl):
            return None
        a0 = zyl[0].Axis().Direction()
        if any(abs(abs(e.Axis().Direction().Dot(a0)) - 1) > 1e-6 for e in deckel):
            return None
        r = {round(z.Radius(), 2) for z in zyl}
        if len(r) != 1 or not 0 < next(iter(r)) <= 30:
            return None
        ach = zyl[0].Axis()
        dx, dy, dz = ach.Direction().X(), ach.Direction().Y(), ach.Direction().Z()
        ox, oy, oz = ach.Location().X(), ach.Location().Y(), ach.Location().Z()
        werte = []
        for f in flaechen:
            for v in _liste(f, TopAbs_VERTEX):
                p = BRep_Tool.Pnt_s(TopoDS.Vertex(v))
                werte.append((p.X() - ox) * dx + (p.Y() - oy) * dy + (p.Z() - oz) * dz)
        h = (max(werte) - min(werte)) if werte else 0.0
        d = 2 * next(iter(r))
        return (d, h) if 0 < h <= GEWINDE_LAENGE_MAX * d else None     # langer Mantel: offenes Rohr (I04)
    except Exception:  # noqa: BLE001 – Erkennung ist Zusatz, sonst bleibt es „nicht messbar“
        return None


GEWINDE_ACHSE_TOL = 0.05       # mm: Achse der Gewindedarstellung so nah an der Achse der Bohrung


def _gewinde_achse(shape):
    """(Achse gp_Ax1, Durchmesser, (von, bis) längs der Achse) einer Gewindedarstellung (gewindeflaeche) oder None."""
    zyl = [z for z in (_zylinder(f) for f in _liste(shape, TopAbs_FACE)) if z is not None]
    if not zyl:
        return None
    ach = zyl[0].Axis()
    werte = [_achslage(ach, BRep_Tool.Pnt_s(TopoDS.Vertex(v))) for v in _liste(shape, TopAbs_VERTEX)]
    return (ach, 2 * zyl[0].Radius(), (min(werte), max(werte))) if werte else None


def _achslage(ach, p):
    """Lage des Punkts p längs der Achse ach [mm]."""
    o, d = ach.Location(), ach.Direction()
    return (p.X() - o.X()) * d.X() + (p.Y() - o.Y()) * d.Y() + (p.Z() - o.Z()) * d.Z()


def _bohrung_auf_achse(k, ach, d_gew, bereich):
    """Ø der Bohrungswand des Körpers k auf der Achse ach (gp_Ax1), kleiner als der Gewinde-Ø d_gew und längs der
    Achse mit dem Bereich (von, bis) der Gewindedarstellung überlappend, oder None."""
    beste = None
    for f in _liste(k, TopAbs_FACE):
        z = _zylinder(f)
        if z is None or abs(abs(z.Axis().Direction().Dot(ach.Direction())) - 1) > 1e-6:
            continue
        if gp_Vec(ach.Location(), z.Axis().Location()).Crossed(_vec(ach.Direction())).Magnitude() > GEWINDE_ACHSE_TOL:
            continue
        d = 2 * z.Radius()
        if not 0.6 * d_gew <= d < d_gew - 0.1 or not _zylinder_innen(f, z):
            continue        # Außenfläche (Bolzen) oder Ø passt nicht zu einem Innengewinde
        werte = [_achslage(ach, BRep_Tool.Pnt_s(TopoDS.Vertex(v))) for v in _liste(f, TopAbs_VERTEX)]
        if not werte or max(werte) < bereich[0] - 0.01 or min(werte) > bereich[1] + 0.01:
            continue
        if beste is None or d > beste:
            beste = d
    return beste


def _achspunkt(ach):
    """Punkt der Achse (gp_Ax1) quer zur Richtung, auf 0,1 mm gerundet: gleiche Achse = gleicher Punkt."""
    o, d = ach.Location(), ach.Direction()
    t = o.X() * d.X() + o.Y() * d.Y() + o.Z() * d.Z()
    return tuple(round(x, 1) + 0.0 for x in (o.X() - t * d.X(), o.Y() - t * d.Y(), o.Z() - t * d.Z()))


def _merkmal_dazu(t, d, nenn, laenge, quelle, **mehr):
    for e in t.gewinde_merkmale:
        if e["d"] == d and e.get("nenn") == nenn and e["quelle"] == quelle and \
                all(e.get(k) == v for k, v in mehr.items()):
            e["anzahl"] += 1
            e["laenge"] = max(e["laenge"] or 0, laenge or 0) or None
            return
    t.gewinde_merkmale.append(dict(d=d, nenn=nenn, laenge=laenge, anzahl=1, quelle=quelle, **mehr))


def gewinde_zuordnen(teile, koerper, markiert=None):
    """Gewindedarstellungen (gewindeflaeche, Creo/SolidWorks: Zylinderfläche ohne Volumen in der Bohrung) der
    Bohrung des Körpers zuordnen, in dem sie stecken (gleiche Achse, Bohrung kleiner als der Gewinde-Ø): das Teil
    bekommt in gewinde_merkmale je Bohrungs-Ø den Nenn-Ø (Ø der Darstellung), die Gewindelänge und die Anzahl, die
    Darstellung einen Hinweis. Gewindeerkennung G3 (Patrick 18.12.2026): vorher wurden sie nur verworfen. Maße und
    Schneidweg der Teile bleiben unverändert."""
    darst = [(t, k) for t, (art, k) in zip(teile, koerper) if t.profilform == GEWINDEFLAECHE]
    belegt = set()      # (Körper, Achspunkt) mit Gewindedarstellung
    wirte = []
    for t, (art, k) in zip(teile, koerper):
        if art == "Flächenmodell offen" or t.profilform in (GEWINDEFLAECHE, VERBUNDKERN):
            continue
        b = Bnd_Box()
        BRepBndLib.Add_s(k, b)
        wirte.append((t, k, b))
    for td, kd in darst:
        a = _gewinde_achse(kd)
        if a is None:
            continue
        ach, d_gew, bereich = a
        bd = Bnd_Box()
        BRepBndLib.Add_s(kd, bd)
        for t, k, b in wirte:
            if b.IsOut(bd):
                continue
            d = _bohrung_auf_achse(k, ach, d_gew, bereich)
            if d is None:
                continue
            d, nenn, lang = round(d, 2), round(d_gew, 2), round(bereich[1] - bereich[0], 2)
            _merkmal_dazu(t, d, nenn, lang, GEWINDEFLAECHE)
            belegt.add((t.koerper, _achspunkt(ach)))
            td.hinweise.append(f"gehört zur Bohrung Ø{d:g} in Körper {t.koerper}".replace(".", ","))
            break
    # Bohrungen mit eigener Farbe (_bohrungen_markiert, beim Lesen bestimmt): nur Hinweis
    from OCP.gp import gp_Ax1
    nach_nr = {t.koerper: t for t in teile}
    for nr, liste in (markiert or {}).items():
        t = nach_nr.get(nr)
        if t is None or t.profilform in (GEWINDEFLAECHE, VERBUNDKERN):
            continue
        for e in liste:
            a = e["achse"]
            if (nr, _achspunkt(gp_Ax1(gp_Pnt(*a[:3]), gp_Dir(*a[3:])))) in belegt:
                continue        # schon mit Gewindedarstellung
            if e.get("farbe"):
                _merkmal_dazu(t, e["d"], None, None, "Farbe", farbe=e["farbe"])


def koerper_messen(gel, i, netz=False, flach_bis=FLACHSTAHL_BIS, auslassen=None):
    """Körper i (ab 1) einer gelesenen Datei messen: Teil mit Importdaten, Bauteilname und Rohnetz, wenn nicht
    messbar. Das Teil lässt sich zwischen Prozessen übergeben (ohne _rahmen, siehe teil_uebergeben)."""
    art, k = gel.koerper[i - 1]
    info = gel.info
    auslassen = auslassen or {}
    try:
        gross = masse_unplausibel(k, art, info.get("einheit") or "") if hasattr(k, "ShapeType") else ""
    except Exception:  # noqa: BLE001 – Vorprüfung darf die Messung nie verhindern
        gross = ""
    if i in auslassen and not gross:
        t = None
        if str(auslassen[i]).startswith("Zeitlimit"):
            fraes = _zeitlimit_vereinfacht(k, gel.name, i, auslassen[i])
            # ein Rohr bleibt ein Rohr, das Frästeil nur als Auswahl (Patrick 17.11.2026)
            t = _zeitlimit_rohr(k, gel.name, i, auslassen[i], fraes) or fraes
        if t is None:
            t = Teil(datei=gel.name, koerper=i)
            t.hinweise.append(f"nicht gemessen: {auslassen[i]}")
    elif art == "Flächenmodell offen" and gewindeflaeche(k):
        # Gewindedarstellung (Zylinderfläche ohne Volumen in Mutter oder Bohrung, Supportpaket 03.12.2026:
        # A751_1241_5 8 × M8 in Muttern, A751_1203_5 M16 im Blech): kein Teil, nur gemeldet
        d, h = gewindeflaeche(k)
        t = Teil(datei=gel.name, koerper=i)
        t.profilform, t.abm_a, t.laenge = GEWINDEFLAECHE, round(d, 2), round(h, 2)
        t.hinweise.append(f"Gewindedarstellung Ø{d:.1f} × {h:.1f} mm (Fläche ohne Volumen in einer Mutter oder "
                          "Bohrung): kein Teil")
    elif art == "Flächenmodell offen":
        t = Teil(datei=gel.name, koerper=i)
        t.hinweise.append("Flächenmodell nicht geschlossen, nicht messbar")
    elif gross:
        t = Teil(datei=gel.name, koerper=i)
        t.hinweise.append(gross)
    elif doppelflaeche(k, art):
        t = Teil(datei=gel.name, koerper=i)
        t.hinweise.append(DOPPELFLAECHE_HINWEIS)
    elif nur_netz(k):
        # Netz ohne exakte Flächen (tesselliertes STEP, AP242): nichts zu messen; die Prüfungen mit OpenCascade
        # stürzten an solchen Flächen ab (Speicherzugriff), daher hier Schluss (K3, 30.11.2026)
        t = Teil(datei=gel.name, koerper=i)
        t.hinweise.append(NUR_NETZ_HINWEIS)
        t.koerperart = NUR_NETZ
        t.einheit, t.meldungen = info["einheit"], info["meldungen"]
        t.bauteil, t.pfad, t.knoten = info["bauteile"].get(i, ("", "", ""))
        t.struktur = info["struktur"]
        t.qualitaet = dict(status="fehlerhaft", toleranz=None, offene_kanten=0, falsch_orientiert=0,
                           freiform_flaechen=0, flaechen=0, fehler={}, hinweise=[NUR_NETZ_HINWEIS], reparatur=None,
                           eingelesen=NUR_NETZ)
        return t
    else:
        try:
            bt = tuple(info["bauteile"].get(i, ("", "")))[:2]
            ersatz = normersatz_von(k, info.get("normersatz"), bt[0])     # Gewindestange ohne Heilung (3.0)
            t = normteil_laut_name(k, gel.name, i, *bt, ersatz=ersatz) if ersatz else \
                None if NORMTEILE_VOLL else normteil_laut_name(k, gel.name, i, *bt)
            form = t if isinstance(t, str) else ""      # Name nennt ein Normteil, die Form passt nicht (E2)
            if t is None or form:
                t = analysiere(k, gel.name, i, netz, flach_bis, gel.info.get("aus_programm", False))
            if form:
                t.hinweise.append(form)
        except Exception as e:  # Messung dieses Körpers gescheitert: melden, andere Körper weiter messen
            t = Teil(datei=gel.name, koerper=i)
            t.hinweise.append(f"Messung fehlgeschlagen: {e or type(e).__name__}")
    t = _geometrie_pruefen(t, k, art, gel, i, netz, flach_bis)
    _vieleckrohr_benennen(t)
    t.einheit, t.meldungen = info["einheit"], info["meldungen"]
    t.bauteil, t.pfad, t.knoten = info["bauteile"].get(i, ("", "", ""))
    t.struktur = info["struktur"]
    if t.meldungen:
        t.hinweise.append(f"{LESER_HINWEIS}: {t.meldungen[0]}"
                          + (f" (+{len(t.meldungen) - 1} weitere)" if len(t.meldungen) > 1 else ""))
    _koerper_daten(t, k, art)
    if netz and not t.netz and not (t.bauteiltyp in ("Blech", "Blech gekantet") and t.alternative is not None
                                    and t.alternative.netz):     # sonst Netz der Profilmessung (step_messen)
        _rohnetz(t, k)
    if t.alternative is not None:       # Importdaten gelten für beide Arten
        for n in ("einheit", "meldungen", "koerperart", "gueltig", "volumen", "oberflaeche", "n_flaechen",
                  "n_kanten", "huelle", "kennung", "bauteil", "pfad", "knoten", "struktur"):
            setattr(t.alternative, n, getattr(t, n))
    for a in (t.arten or {}).values():  # ebenso für die übrigen Arten (step_arten)
        for n in ("einheit", "meldungen", "koerperart", "gueltig", "volumen", "oberflaeche", "n_flaechen",
                  "n_kanten", "huelle", "kennung", "bauteil", "pfad", "knoten", "struktur"):
            setattr(a, n, getattr(t, n))
    if getattr(t, "_volumen_rohr", None):  # Rohr als Vollkörper gezeichnet (step_vollrohr): Volumen des Rohrs
        t.volumen = t._volumen_rohr
    t._rohr = getattr(t, "_rahmen", None) is not None       # Hohlprofil mit Abwicklung (Anbauteile)
    return t


VIELECK_FLAECHE_TOL = 0.01     # Querschnitt der Messung ↔ Formel (Innenkontur parallel um die Wand), relativ
VIELECK_HINWEIS = "Vieleckrohr erkannt"


def _vieleckrohr_benennen(t):
    """Algorithmus 3.0 Q2 (E-4, Patrick 16.12.2026): ein als Sonderprofil gemessenes regelmäßiges Vieleckrohr
    (Außenkontur regelmäßig, _vieleck) wird zur Profilform „Vieleckrohr“ (Profil-ID 'PG6 40x2'), wenn die Wand sicher
    gemessen ist und der gemessene Querschnitt auf 1 % zur Formel passt (Innenkontur parallel um die Wand; eine
    runde Bohrung wie bei einer Mutter passt nicht und bleibt Sonderprofil). Erst ganz am Ende der Messung: alle
    Messwerte, Konturen, Enden und Art-Entscheidungen bleiben wie beim Sonderprofil (abm_a/abm_b = Hüllrechteck wie
    gemessen); nur Name, Sicherheit und Profil-Vorschlag ändern sich."""
    v = getattr(t, "_vieleck", None)
    if not v or t.profilform != "Sonderprofil" or t.bauteiltyp != "Profil" or t.kammern != 1 or t.normprofil \
            or t.sicherheit.get("wandstaerke") != "sicher" or not t.wandstaerke or not t.flaeche:
        return False
    n, sw_, _kante = v
    s = t.wandstaerke
    if 2 * s >= sw_:
        return False
    soll = n * math.tan(math.pi / n) * ((sw_ / 2) ** 2 - (sw_ / 2 - s) ** 2)
    if abs(t.flaeche - soll) > VIELECK_FLAECHE_TOL * soll:
        return False
    t.profilform = "Vieleckrohr"
    t.sicherheit["profil"] = "sicher"
    t._vieleck_sw = sw_
    t.hinweise = [h for h in t.hinweise if not h.startswith(VIELECK_HINWEIS)]
    return True


def teil_uebergeben(t):
    """Teil ohne die OpenCascade-Daten (_rahmen), damit es sich an einen anderen Prozess schicken lässt. Auch die
    Auswahl-Messungen der Auswahl (alternative.alternative, geschlossen, Arten) haben einen: 0003-400-001 hing sonst
    beim Import (Patrick 06.11.2026)."""
    offen, gesehen = [t], set()
    while offen:
        x = offen.pop()
        if x is None or id(x) in gesehen or not hasattr(x, "__dict__"):
            continue
        gesehen.add(id(x))
        x.__dict__.pop("_rahmen", None)
        offen += [getattr(x, "alternative", None), getattr(x, "geschlossen", None),
                  *((getattr(x, "arten", None) or {}).values())]
    return t


def _ocp_teilen():
    """copy.deepcopy teilt OpenCascade-Formen (TopoDS_*) statt sie zu kopieren (lassen sich nicht kopieren; eine
    gespeicherte Form an einer Auswahl-Messung brach sonst den ganzen Import einer Baugruppe ab, Patrick 05.11.2026)."""
    import copy
    import OCP.TopoDS as td
    for n in dir(td):
        k = getattr(td, n)
        if n.startswith("TopoDS_") and isinstance(k, type):
            copy._deepcopy_dispatch.setdefault(k, lambda x, memo: x)


def _instanz(vorbild, nr, info, v):
    """Teil für Körper nr als verschobene Kopie des gemessenen Vorbilds (Lage um v verschoben)."""
    import copy
    rahmen = vorbild.__dict__.pop("_rahmen", None)
    # OpenCascade-Körper lassen sich nicht kopieren: auch die _rahmen der Auswahl-Messungen (Alternative, Arten,
    # offenes Rohr) für die Kopie abnehmen (Kantteil mit Profil-Auswahl in einer Baugruppe, Patrick 05.11.2026)
    weg, offen, gesehen = [], [vorbild], set()
    while offen:
        x = offen.pop()
        if x is None or id(x) in gesehen or not hasattr(x, "__dict__"):
            continue
        gesehen.add(id(x))
        if x is not vorbild and "_rahmen" in x.__dict__:
            weg.append((x, x.__dict__.pop("_rahmen")))
        offen += [getattr(x, "alternative", None), getattr(x, "geschlossen", None),
                  *((getattr(x, "arten", None) or {}).values())]
    _ocp_teilen()
    try:
        t = copy.deepcopy(vorbild)
    finally:
        if rahmen is not None:
            vorbild._rahmen = rahmen
        for x, r in weg:
            x._rahmen = r
    t.koerper = nr
    t.bauteil, t.pfad, t.knoten = info["bauteile"].get(nr, ("", "", ""))
    for x in (t, t.alternative):
        if x is None:
            continue
        if x is not t:
            x.koerper, x.bauteil, x.pfad, x.knoten = nr, t.bauteil, t.pfad, t.knoten
        if x.ende_a_global:
            x.ende_a_global = tuple(a + b for a, b in zip(x.ende_a_global, v))
    if rahmen is not None:
        tr = gp_Trsf()
        tr.SetTranslation(gp_Vec(*v))
        t._rahmen = dict(rahmen, solid=rahmen["solid"].Moved(TopLoc_Location(tr)))
    return t


def _instanz_gedreht(vorbild, nr, info, rel, koerper):
    """Teil für Körper nr als gedrehte Kopie des gemessenen Vorbilds (rel wie _gedrehte): Messwerte gleich, Einbaulage
    (Ende A, Achse, X) und Hüllquader in Dateilage für die Kopie."""
    t = _instanz(vorbild, nr, info, (0.0, 0.0, 0.0))
    if getattr(t, "_rahmen", None) is not None:      # OpenCascade-Körper des Vorbilds: in die Lage der Kopie
        tr = gp_Trsf()
        tr.SetValues(*rel)
        r = vorbild._rahmen
        t._rahmen = dict(r, solid=r["solid"].Moved(TopLoc_Location(tr)))

    def punkt(p):
        return tuple(rel[4 * a] * p[0] + rel[4 * a + 1] * p[1] + rel[4 * a + 2] * p[2] + rel[4 * a + 3]
                     for a in range(3))

    def richtung(d):
        return tuple(rel[4 * a] * d[0] + rel[4 * a + 1] * d[1] + rel[4 * a + 2] * d[2] for a in range(3))
    offen, gesehen = [t], set()
    while offen:
        x = offen.pop()
        if x is None or id(x) in gesehen or not hasattr(x, "ende_a_global"):
            continue
        gesehen.add(id(x))
        if x.ende_a_global:
            x.ende_a_global = punkt(x.ende_a_global)
        if x.achse_global:
            x.achse_global = richtung(x.achse_global)
        if x.x_global:
            x.x_global = richtung(x.x_global)
        if x.netz and "lage" in x.netz:     # Rohnetz in Dateilage: für diese Lage neu
            x.netz = None
            _rohnetz(x, koerper)
        offen += [x.alternative, *((x.arten or {}).values())]
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(koerper, box, False, False)
    if not box.IsVoid():
        u, o = box.CornerMin(), box.CornerMax()
        huelle = (o.X() - u.X(), o.Y() - u.Y(), o.Z() - u.Z())
        for x in [t, t.alternative, *((t.arten or {}).values())]:
            if x is not None:
                x.huelle = huelle
    return t


REPARATUR_MESSEN = True     # Messung gescheitert und Reparatur Klasse 1: reparierten Körper messen (step_qualitaet)


NUR_NETZ = "nur Netz"
NUR_NETZ_HINWEIS = ("nur Netz ohne exakte Flächen (Maße netzbegrenzt): nicht messbar, bitte STEP mit Volumenkörper "
                    "(B-Rep) anfordern")


def nur_netz(k):
    """True, wenn der Körper Flächen ohne Geometrie hat (nur Dreiecke aus einem tessellierten STEP)."""
    try:
        if not hasattr(k, "ShapeType"):
            return False
        ex = TopExp_Explorer(k, TopAbs_FACE)
        n = 0
        while ex.More():
            if BRep_Tool.Surface_s(TopoDS.Face(ex.Current())) is None:
                return True
            n += 1
            ex.Next()
        return False
    except Exception:  # noqa: BLE001 – im Zweifel normal messen
        return False


def _nicht_gemessen(t):
    return not t.bauteiltyp and not t.profilform and not t.drehfraes


def _geometrie_pruefen(t, k, art, gel, i, netz, flach_bis):
    """Geometrieprüfung des gelesenen Körpers (step_qualitaet.koerper_pruefen) in t.qualitaet. Ist die Messung
    gescheitert und der Körper sicher reparierbar (Klasse 1), wird der reparierte Körper gemessen; die Importdaten
    (gültig, Volumen, Flächen) bleiben die des gelesenen Körpers, Hinweis und Protokoll sagen es."""
    import step_qualitaet
    if art == "Flächenmodell offen" and not hasattr(k, "ShapeType"):
        return t
    uhr = time.monotonic()
    try:
        from OCP.BRepCheck import BRepCheck_Analyzer
        gueltig = bool(BRepCheck_Analyzer(k).IsValid())
        q, repariert = step_qualitaet.koerper_pruefen(k, art, gueltig, (gel.info.get("kopf") or {}).get(
            "unsicherheit_mm"))
    except Exception:  # noqa: BLE001 – Prüfung ist Zusatz
        return t
    if repariert is not None and REPARATUR_MESSEN and _nicht_gemessen(t) and art != "Flächenmodell offen" and \
            not any(h.startswith(UNPLAUSIBEL_HINWEIS) for h in t.hinweise):
        try:
            t2 = analysiere(repariert, gel.name, i, netz, flach_bis, gel.info.get("aus_programm", False))
        except Exception:  # noqa: BLE001 – dann bleibt es beim Ergebnis des gelesenen Körpers
            t2 = None
        if t2 is not None and not _nicht_gemessen(t2):
            r = q["reparatur"]
            t2.hinweise.insert(0, "Geometrie ungültig, mit sicher reparierter Kopie gemessen (Abweichung Hülle "
                               f"{(r['abweichung'] or {}).get('huelle_mm') or 0:.4f} mm) – prüfen")
            q["gemessen_mit_reparatur"] = True
            t = t2
    if t.kanten:
        q["kantenkatalog"] = t.kanten
    t.qualitaet = q
    t._gueltig_vorab = gueltig
    ph = gel.info.setdefault("phasen", {})
    ph["pruefen_s"] = ph.get("pruefen_s", 0.0) + time.monotonic() - uhr
    return t


def _datei_pruefung(gel, out):
    """Datei-Abgleich (CAD-Prüfwerte, doppelte Körper) und Kennzahlen je Datei in t.qualitaet / t.pruefung_datei."""
    import step_qualitaet
    uhr = time.monotonic()
    vol = {t.koerper: (t.volumen, t.oberflaeche) for t in out if t.koerper and t.volumen is not None
           and t.koerperart not in ("Flächenmodell offen", NUR_NETZ)}
    erg = step_qualitaet.datei_pruefen(gel.koerper, gel.gleich, gel.info.get("bauteile") or {},
                                       gel.info.get("kopf"), vol)
    for t in out:
        q = t.qualitaet
        if q is None:
            continue
        if t.koerper in erg["doppelt"] or t.koerper in erg["cad"]:
            q = t.qualitaet = dict(q)       # Kopien teilen sonst das dict des Vorbilds
        if t.koerper in erg["doppelt"]:
            q["doppelt_zu"] = erg["doppelt"][t.koerper]
            q["hinweise"] = list(q.get("hinweise") or []) + [
                f"liegt deckungsgleich auf Körper {erg['doppelt'][t.koerper]} (doppelt im CAD?)"]
            if q.get("status") == "korrekt":
                q["status"] = "unsicher"
            t.hinweise.append(f"liegt deckungsgleich auf Körper {erg['doppelt'][t.koerper]} (doppelt im CAD?), "
                              "Anzahl prüfen")
        if t.koerper in erg["cad"]:
            c = q["cad_referenz"] = erg["cad"][t.koerper]
            if c["status"] == "abweichung":
                q["status"] = "fehlerhaft" if q.get("status") != "reparierbar" else q["status"]
                t.hinweise.append("Volumen/Oberfläche weichen von den Prüfwerten des Original-CAD ab, Messwerte prüfen")
            elif c["status"] == "prüfen" and q.get("status") == "korrekt":
                q["status"] = "unsicher"
    geo = (gel.info.get("kopf") or {}).get("geometrie") or {}
    if geo.get("netzbegrenzt"):     # facettiert/Netz ohne exakte Kurven (K3): nie still „korrekt“
        for t in out:
            q = t.qualitaet
            if q is None or t.koerperart == NUR_NETZ:
                continue
            q = t.qualitaet = dict(q)
            q["hinweise"] = list(q.get("hinweise") or []) + [geo["hinweis"]]
            if q.get("status") == "korrekt":
                q["status"] = "unsicher"
            if geo["hinweis"] not in t.hinweise:
                t.hinweise.append(geo["hinweis"])
    profil = gel.info.get("pruefprofil")
    for t in out:      # Prüfumfang je Körper (C-2026-002 Paket 1): Status bleibt, Einschränkungen daneben
        q = t.qualitaet
        if q is None:
            continue
        netz = bool(geo.get("netzbegrenzt")) or t.koerperart == NUR_NETZ or q.get("eingelesen") == NUR_NETZ
        umfang, liste = step_qualitaet.pruefumfang(q, profil, netz)    # je Körper: Netzkörper auch in Mischdateien
        hk = step_qualitaet.herkunft(q, gel.info.get("kopf"), profil, gel.info.get("heilung"),
                                     gel.info.get("naehen"), len(gel.koerper) == 1)     # Paket 2: Herkunft
        t.qualitaet = dict(q, pruefumfang=umfang, einschraenkungen=liste, herkunft=hk)
    zus = step_qualitaet.datei_zusammenfassung(gel.info.get("kopf"), [t.qualitaet for t in out])
    if profil:
        zus = dict(zus, pruefprofil=profil)
    try:        # Kanten laut Datei gegen gelesene Kanten (step_kantenkatalog, K1): nur gemeldet
        import step_kantenkatalog
        zus = dict(zus, kantenzahl=step_kantenkatalog.datei_vergleich(
            (gel.info.get("kopf") or {}).get("kanten_datei"), step_kantenkatalog.gelesene_kanten(gel.koerper)))
    except Exception as e_:  # noqa: BLE001 – Zusatz: nur melden, nie die Messung stören
        zus = dict(zus, kantenzahl=dict(datei=None, gelesen=None, hinweis=f"nicht gezählt: {type(e_).__name__}"))
    for t in out:
        t.pruefung_datei = zus
    ph = gel.info.setdefault("phasen", {})
    ph["pruefen_s"] = ph.get("pruefen_s", 0.0) + time.monotonic() - uhr


def datei_abschliessen(gel, teile, netz=False, flach_bis=FLACHSTAHL_BIS, auslassen=None, melden=None):
    """Gemessene Teile {Körpernummer: Teil} einer Datei vervollständigen: Kopien für gleiche Körper, dann die
    Auswertungen über die ganze Baugruppe (Anbauteile, Verbundprofile, Nahtkandidaten). Ergebnis: Liste der Teile
    in der Reihenfolge der Körper. auslassen[n + 1] (n = Zahl der Körper): diese Auswertungen auslassen. melden(i, n)
    wie analysiere_datei: vor jeder Kopie und jedem nachgemessenen Körper, n + 1 vor den Auswertungen. So zählt das
    Zeitlimit je Schritt; vorher lief es über Kopien und Auswertungen zusammen, die Aufsicht brach den Abschluss großer
    Baugruppen immer wieder ab und begann ihn neu (0003-400-001: endlos, Patrick 06.11.2026)."""
    koerper, info = gel.koerper, gel.info
    auslassen = dict(auslassen or {})
    for i, (vnr, _) in gel.gleich.items():         # Kopien eines ausgelassenen Körpers ebenso
        if vnr in auslassen and i not in auslassen:
            auslassen[i] = auslassen[vnr]
    out, da = [], dict(teile)       # da: auch Kopien (eine verschobene Kopie kann eine gedrehte Kopie als Vorbild haben)
    for i in range(1, len(koerper) + 1):
        if i in teile:
            out.append(teile[i])
            da[i] = out[-1]
            continue
        if melden:
            melden(i, len(koerper))
        if i in gel.gleich and gel.gleich[i][0] in da and i not in auslassen:
            vnr, v = gel.gleich[i]
            t = _instanz(da[vnr], i, info, v)
            if netz and t.netz and "lage" in t.netz:     # Rohnetz in Dateilage: für diese Lage neu
                t.netz = None
                _rohnetz(t, koerper[i - 1][1])
            out.append(t)
        elif i in gel.gedreht and uebertragbar(teile.get(gel.gedreht[i][0])) and i not in auslassen:
            vnr, rel = gel.gedreht[i]
            out.append(_instanz_gedreht(teile[vnr], i, info, rel, koerper[i - 1][1]))
        else:
            out.append(koerper_messen(gel, i, netz, flach_bis, auslassen))
        da[i] = out[-1]

    def rahmen(t):          # Abwicklung eines Rohrs, das in einem anderen Prozess gemessen wurde: neu messen
        if getattr(t, "_rahmen", None) is None:
            t._rahmen = getattr(koerper_messen(gel, t.koerper, False, flach_bis), "_rahmen", None)
        return t._rahmen
    n = len(koerper)
    if melden:
        melden(n + 1, n)
    if n + 1 in auslassen:
        if out:
            out[0].hinweise.append(f"Anbauteile, Verbund und Nahtkandidaten nicht bestimmt: {auslassen[n + 1]}")
        naehte = []
    elif info.get("aus_programm"):
        # Körper aus Maschinenprogrammen (LST-Fertigungsauftrag mit mehreren Programmen, BPF, TUBX): jedes Programm
        # ist ein eigenes Rohr, alle liegen im Nullpunkt der Maschine übereinander – keine Baugruppe. Sonst wurde ein
        # Rohr als Verbundkern im anderen erkannt (Importengine 2.0, 2026-44094_1: P30 in P10)
        naehte = []
    else:
        import step_gravurkoerper
        try:        # Schrift/Markierung als eigener Körper: Gravur des Rohrs, kein Teil (Patrick 29.10.2026)
            weg = step_gravurkoerper.zuordnen(out, koerper, netz, rahmen)
        except Exception:  # Zuordnung der Baugruppe darf die Messung nie verhindern
            weg = set()
        try:        # Schweißnaht als eigener Körper: kein Teil, die Naht kommt aus dem Stoß (Patrick 17.11.2026)
            import step_nahtkoerper
            weg |= step_nahtkoerper.zuordnen(out, koerper, weg)
        except Exception:  # Zuordnung der Baugruppe darf die Messung nie verhindern
            pass
        teile_, koerper_ = step_gravurkoerper.ohne(out, koerper, weg)
        try:
            _beruehrende_anbauteile(teile_, koerper_, netz, rahmen)
        except Exception:  # Zuordnung der Baugruppe darf die Messung nie verhindern
            pass
        try:
            _verbund_pruefen(teile_, koerper_)
        except Exception:  # wie oben
            pass
        try:        # Gewindedarstellung der Bohrung zuordnen (Gewindeerkennung G3)
            gewinde_zuordnen(teile_, koerper_, info.get("bohrungen_markiert"))
        except Exception as e_:  # noqa: BLE001 – Zusatz: nie die Messung verhindern, Grund als Hinweis
            if teile_:
                teile_[0].hinweise.append(f"Gewinde nicht der Bohrung zuordenbar ({type(e_).__name__})")
        stand = dict(vollstaendig=True)
        try:
            naehte = _nahtkandidaten(teile_, koerper_, info.get("struktur"), rahmen, stand)
        except Exception as f:  # Nahtkandidaten sind ein Vorschlag: nie die Messung verhindern
            naehte, stand["vollstaendig"] = [], False
            stand.setdefault("fehler", []).append(str(f) or type(f).__name__)
        if out and stand.get("fehler"):     # nicht still verwerfen (Patrick 04.11.2026: Baugruppe ohne Nähte)
            out[0].hinweise.append(f"Nahtkandidaten unvollständig: {len(stand['fehler'])} Fehler ("
                                   f"{stand['fehler'][0]}), Nähte im Editor prüfen")
        elif out and not stand["vollstaendig"]:
            out[0].hinweise.append(f"Nahtkandidaten unvollständig: mehr als {NAHT_PAARE_MAX} Teilepaare, Nähte im "
                                   "Editor prüfen")
        try:
            _erreichbarkeit(naehte, teile_, koerper_, stand)
        except Exception:  # Erreichbarkeit ist ein Vorschlag: nie die Messung verhindern
            pass
        if stand["vollstaendig"] and teile_:
            teile_[0].ohne_naht = _ohne_naht(teile_, koerper_, naehte)
    for t in out:
        t.naehte = naehte
        if t.alternative is not None:
            t.alternative.naehte = naehte
    try:
        _datei_pruefung(gel, out)
    except Exception as e:  # noqa: BLE001 – Prüfung ist Zusatz, nie die Messung verhindern; Grund festhalten
        for t in out:
            t.pruefung_datei = dict(fehler=f"Datei-Prüfung nicht möglich: {type(e).__name__}")
    for t in out:
        teil_uebergeben(t)
        t.__dict__.pop("_rohr", None)
    return out


def analysiere_datei(pfad, netz=False, flach_bis=FLACHSTAHL_BIS, auslassen=None, melden=None, gel=None):
    """Alle Körper einer STEP-Datei messen. Je Körper ein Teil, auch für nicht messbare (Flächenmodell offen,
    Messfehler) – mit Hinweis statt Maßen. Wirft ValueError, wenn die Datei nicht lesbar ist.
    auslassen = {Körpernummer: Grund}: diese Körper nicht messen (z. B. Zeitlimit überschritten), nur Importdaten
    und Rohnetz; n + 1 = die Auswertungen über die Baugruppe. melden(i, n): vor jedem gemessenen Körper aufgerufen
    (i = 0: Datei gelesen, i = n + 1: Auswertungen), für Fortschritt und Zeitlimit. Gleiche Körper (verschobene
    Kopien, gedrehte Bleche/Dreh-/Frästeile) werden nur einmal gemessen. gel: schon gelesene Datei (datei_lesen)."""
    gel = gel or datei_lesen(pfad)
    if not gel.koerper:
        t = Teil(datei=gel.name, koerper=0, einheit=gel.info["einheit"], meldungen=gel.info["meldungen"])
        t.hinweise.append("Kein Körper und keine Fläche in der Datei")
        return [t]
    n = len(gel.koerper)
    auslassen = auslassen or {}
    if melden:
        melden(0, n)
    teile = {}
    uhr = time.monotonic()
    import step_abwicklungskern as ak
    n_prot = len(ak.PROTOKOLL)
    _EIGENSCHAFTEN.clear()
    ZAEHLER.clear()
    for i in range(1, n + 1):
        if i in gel.gleich and i not in auslassen:
            continue
        if i in gel.gedreht and uebertragbar(teile.get(gel.gedreht[i][0])) and i not in auslassen:
            continue        # gedrehte Kopie eines Blechs/Dreh-/Frästeils: Messung des Vorbilds (datei_abschliessen)
        if melden:
            melden(i, n)
        teile[i] = koerper_messen(gel, i, netz, flach_bis, auslassen)
    ph = gel.info.setdefault("phasen", {})      # Dauer je Schritt (Benchmark, Master-Auftrag 21.11.2026)
    ph.update(messen_s=time.monotonic() - uhr, gemessen=len(teile))
    ph["zaehler"] = {k: round(v, 3) if isinstance(v, float) else v for k, v in ZAEHLER.items()}
    if ak.MODUS != "aus":           # Abwicklungskern: Methode je Profilmessung (Tempo-Protokoll, Support-Paket)
        ph["abwicklungskern"] = ak.zusammenfassen(ak.PROTOKOLL[n_prot:])
        del ak.PROTOKOLL[:-ak.PROTOKOLL_MAX]        # langer Lauf: nur die letzten Einträge behalten
    uhr = time.monotonic()
    out = datei_abschliessen(gel, teile, netz, flach_bis, auslassen, melden)
    ph["abschluss_s"] = time.monotonic() - uhr  # Kopien, Anbauteile, Verbund, Nähte
    return out
