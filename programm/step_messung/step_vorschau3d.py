"""Sofortige 3D-Vorschau beim STEP-Import (Entwicklungsauftrag Patrick 01.12.2026 „STEP-Import mit sofortiger
3D-Vorschau und progressiver Geometrieverarbeitung“).

Befund aus dem Audit (docs/performance/vorschau3d_0112.md): Das Bauteil war erst im 3D zu sehen, wenn die ganze
Messung fertig war (STEP-Import.exe misst alle Körper, danach baut das Programm den Prüfdialog). Das Einlesen und
Heilen der STEP-Datei braucht aber nur einen kleinen Teil der Zeit; die Zeit steckt im Messen der Körper. Darum
liest dieser eigene, kleine Prozess die Datei noch einmal, macht daraus ein grobes Dreiecksnetz (BRepMesh von
OpenCascade, wenige Zehntelsekunden) und meldet es sofort; danach ein feineres Netz für eine schönere Darstellung.

Regeln (Abschnitt 8 des Auftrags):

- Das Netz ist reine Darstellung. Nichts im Programm rechnet damit: Maße, Konturen, Schneidweg, Abwicklung und Preis
  kommen weiter nur aus der Messung (exakte B-Rep-Geometrie). Das Programm zeigt die Vorschau ohne Messwerkzeuge.
- Eigener Prozess: Die Messung bleibt bitgleich, weil kein Objekt der Messung angefasst wird (BRepMesh hängt sein
  Netz an die Flächen; in einem gemeinsamen Prozess könnte das spätere Rechnungen beeinflussen). Stürzt die Vorschau
  ab, trifft es nur die Vorschau. Abbrechen = Prozess beenden; damit ist auch der Speicher frei.
- Lage wie in der Datei (Koordinaten in mm, wie die Messung sie liest), je Körper eine Farbe (Arten F0 … F11 der
  Baugruppen-Ansicht), Punkte auf 0,01 mm gerundet.

Aufruf (über step_messen.main, dieselbe STEP-Import.exe):
    STEP-Import.exe --vorschau ORDNER [--cache ORDNER] [--stufen grob,fein] (--liste DATEILISTE.txt | DATEI ...)

Je fertigem Netz eine Zeile auf stdout:
    VORSCHAU {"nr": n, "dateien": m, "datei": Name, "stufe": "grob"|"fein", "netz": Pfad, "dreiecke": D,
              "koerper": K, "s": Sekunden seit Start, "speicher": true|false}
Bei einer nicht lesbaren Datei bzw. einem anderen Format: VORSCHAU {"nr": n, …, "fehler": Text}.

Dienst (Plan „STEP sofort beim Klick anzeigen“ V6, 17.12.2026): STEP-Import.exe --vorschau ORDNER --dienst bleibt
offen (OpenCascade schon geladen) und liest Aufträge zeilenweise von stdin: {"nr": n, "datei": Pfad, "stufen":
["grob", "fein"], "cache": Ordner|null}; "ende" oder Dateiende beendet ihn. Je Auftrag dieselben VORSCHAU-Zeilen
(s = Sekunden seit Eingang des Auftrags), danach DIENST {"fertig": n}. Beim Start: DIENST {"bereit": true}.

Zwischenspeicher (Abschnitt 7): Eintrag vorschau_<Schlüssel> im Zwischenspeicher-Ordner der Messung (wird mit ihm
nach Größe aufgeräumt). Schlüssel = SHA-256 des Dateiinhalts + VERFAHREN + Stufe mit ihren Parametern +
OpenCascade-Version + Leser-Einstellungen. Ein Eintrag wird vor dem Laden geprüft (Kopf, Schlüssel, Netz lesbar und
gültig); ein beschädigter wird gelöscht und neu gerechnet. Nur der Dateiname zählt nie.
"""
import hashlib
import json
import math
import os
import shutil
import sys
import time
from pathlib import Path

ENDUNGEN_STEP = (".step", ".stp")
ENDUNGEN_IGES = (".igs", ".iges")
TEILFARBEN_N = 12           # Arten F0 … F11 (netz_daten.TEILFARBEN)
# Stufen: Sehnenabweichung als Anteil der Diagonale des Hüllquaders (mit Grenzen in mm) und Winkel in rad
STUFEN = {"grob": dict(anteil=1 / 120, min_mm=0.05, max_mm=20.0, winkel=0.9),
          "fein": dict(anteil=1 / 600, min_mm=0.01, max_mm=4.0, winkel=0.45)}
# Mehr Dreiecke zeichnet die 3D-Ansicht (QPainter) nicht flüssig: die feine Stufe entfällt, wenn sie mehr hätte
FEIN_HOECHSTENS = 400_000
_hier = str(Path(__file__).resolve().parent)
if _hier not in sys.path:
    sys.path.insert(0, _hier)
# gemeinsam mit der Messung (C-2026-002 Paket 1b): große Dateien ohne die zwei langsamen Prüfungen lesen
from step_heilung import GROSS_AB_MB, SCHNELL_OHNE, form_gueltig, schnell_einstellen  # noqa: E402,F401
SCHNELL_STAND = 3           # 3: nach ReadFile vollständig gesetzt, ungültig → voll neu (Paket 1b): Teil des Schlüssels


def _ocp_version(cache=None):
    """Version von OpenCascade (Teil des Schlüssels). Erst aus den Paketdaten, dann aus dem gemerkten Stand im
    Speicher-Ordner, wenn er von derselben .exe stammt (V3: ein Treffer braucht OCP gar nicht; die STEP-Import.exe hat
    keine Paketdaten und lud OCP bisher nur dafür), sonst aus OCP selbst."""
    from importlib.metadata import PackageNotFoundError, version
    try:
        return "cadquery-ocp " + version("cadquery-ocp")
    except (PackageNotFoundError, ValueError):
        pass        # keine Paketdaten (z. B. STEP-Import.exe): gemerkter Stand oder OCP selbst
    if cache:
        st = stand_lesen(cache)
        if st is not None and st.get("exe") == exe_kennung(sys.executable):
            return st["ocp"]
    try:
        import OCP
        return str(getattr(OCP, "__version__", "") or "")
    except ImportError:
        return ""


def abweichung(diagonale, stufe):
    """Sehnenabweichung [mm] und Winkel [rad] der Stufe für ein Modell mit dieser Diagonale des Hüllquaders."""
    s = STUFEN[stufe]
    return min(s["max_mm"], max(s["min_mm"], (diagonale or 0.0) * s["anteil"])), s["winkel"]


def stand(cache=None):
    """Stand dieses Vorschau-Prozesses (vorschau_netz.schluessel, V3)."""
    return dict(verfahren=VERFAHREN, stufen=STUFEN, ocp=_ocp_version(cache), gross_ab_mb=GROSS_AB_MB,
                schnell_stand=SCHNELL_STAND, exe=exe_kennung(sys.executable))


def schluessel(pfad, stufe, cache=None):
    """Schlüssel des Zwischenspeichers: Inhalt der Datei (nie nur der Name), Verfahren, Stufe mit Parametern,
    OpenCascade-Version und die Leser-Einstellung für große Dateien (vorschau_netz.schluessel, auch im Programm)."""
    return vorschau_netz.schluessel(pfad, stufe, stand(cache))


# ------------------------------------------------------------------ Netz prüfen, schreiben, lesen
# Format und Prüfung teilt sich die Vorschau mit dem Programm (rohrlaser/vorschau_netz.py, ohne Qt und OpenCascade)
_sys_pfad = str(Path(__file__).resolve().parents[1])
if _sys_pfad not in sys.path:
    sys.path.insert(0, _sys_pfad)
from rohrlaser import vorschau_netz  # noqa: E402
from rohrlaser.vorschau_netz import (VERFAHREN, VORSILBE, exe_kennung, netz_gueltig, netz_lesen, netz_schreiben,  # noqa: E402,F401
                                      stand_lesen, stand_schreiben)


def speicher_laden(ordner, schl):
    """Eintrag aus dem Zwischenspeicher prüfen und laden: (Kopf, Netz) oder None; ein beschädigter Eintrag wird
    gelöscht (er wird dann neu gerechnet)."""
    if not ordner:
        return None
    eintrag = Path(ordner) / (VORSILBE + schl)
    datei = eintrag / "netz.bin"
    if not datei.is_file():
        return None
    erg = netz_lesen(datei, dict(schluessel=schl))
    if erg is None:
        shutil.rmtree(eintrag, ignore_errors=True)
        return None
    try:
        os.utime(eintrag)           # zuletzt benutzt: räumt die Größengrenze zuletzt weg
    except OSError:
        pass
    return erg


def speicher_schreiben(ordner, schl, netz, kopf):
    if not ordner:
        return
    try:
        ziel = Path(ordner) / (VORSILBE + schl)
        neu = Path(ordner) / (VORSILBE + schl + ".neu")
        shutil.rmtree(neu, ignore_errors=True)
        neu.mkdir(parents=True)
        netz_schreiben(neu / "netz.bin", netz, kopf)
        shutil.rmtree(ziel, ignore_errors=True)
        os.replace(neu, ziel)
    except OSError:
        pass            # Speicher ist nur Beschleunigung


# ------------------------------------------------------------------ Lesen und Netz rechnen (OpenCascade)
def _normersatz(pfad):
    """Pfad einer Kopie, in der Gewindestangen schon als Zylinder stehen (step_normersatz, wie die Messung seit
    Algorithmus 3.0), sonst None. OpenCascade schreibt beim Erzeugen auf Dateideskriptor 1; der gehört hier den
    VORSCHAU-Zeilen, deshalb wird er solange umgeleitet."""
    import step_normersatz
    try:
        sys.stdout.flush()
        alt = os.dup(1)
    except (OSError, ValueError):
        return step_normersatz.ersetzen(pfad)[0]
    try:
        with open(os.devnull, "wb") as leer:
            os.dup2(leer.fileno(), 1)
            return step_normersatz.ersetzen(pfad)[0]
    finally:
        os.dup2(alt, 1)
        os.close(alt)


def lesen(pfad):
    """STEP/IGES lesen und heilen wie der Leser der Messung (ohne Baugruppenstruktur). Ergebnis: Form. Wirft
    ValueError, wenn die Datei nicht lesbar ist. Gewindestangen liest die Vorschau wie die Messung ohne Heilung als
    Zylinder (step_normersatz, die Kopie wird danach gelöscht)."""
    endung = Path(pfad).suffix.lower()
    kopie = None if endung in ENDUNGEN_IGES else _normersatz(pfad)
    try:
        return _lesen(kopie or pfad, endung)
    finally:
        if kopie:
            try:
                os.unlink(kopie)
            except OSError:
                pass


def _lesen(pfad, endung):
    from OCP.IFSelect import IFSelect_RetDone
    if endung in ENDUNGEN_IGES:
        from OCP.IGESControl import IGESControl_Reader
        r = IGESControl_Reader()
    else:
        from OCP.STEPControl import STEPControl_Reader
        r = STEPControl_Reader()
    if r.ReadFile(str(pfad)) != IFSelect_RetDone:
        raise ValueError("Datei nicht lesbar (leer, kein STEP/IGES oder Syntaxfehler)")
    schnell = endung not in ENDUNGEN_IGES and schnell_einstellen(r, pfad)   # nach ReadFile, wie die Messung
    r.TransferRoots()
    form = r.OneShape()
    if schnell and not form_gueltig(form):      # wie die Messung: ungültig schnell gelesen → voll neu lesen
        r = STEPControl_Reader()
        r.ReadFile(str(pfad))
        r.TransferRoots()
        form = r.OneShape()
    if form is None or form.IsNull():
        raise ValueError("Datei ohne Geometrie")
    return form


def _teile(form):
    """Körper der Form in Reihenfolge, danach lose Flächen (Flächenmodell) als ein Teil."""
    from OCP.BRep import BRep_Builder
    from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS_Compound
    teile = []
    ex = TopExp_Explorer(form, TopAbs_SOLID)
    while ex.More():
        teile.append(ex.Current())
        ex.Next()
    lose = TopoDS_Compound()
    b = BRep_Builder()
    b.MakeCompound(lose)
    n_lose = 0
    ex = TopExp_Explorer(form, TopAbs_FACE, TopAbs_SOLID)
    while ex.More():
        b.Add(lose, ex.Current())
        n_lose += 1
        ex.Next()
    if n_lose:
        teile.append(lose)
    return teile


def diagonale(form):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    box = Bnd_Box()
    BRepBndLib.Add_s(form, box)
    if box.IsVoid():
        return 0.0, None
    a, b = box.CornerMin(), box.CornerMax()
    return math.dist((a.X(), a.Y(), a.Z()), (b.X(), b.Y(), b.Z())), [a.X(), a.Y(), a.Z(), b.X(), b.Y(), b.Z()]


def netz_rechnen(form, stufe, diag=None):
    """Dreiecksnetz der Form in Dateilage für die 3D-Ansicht: {p, t: {F<k>: …}, l: {}, global: True}. Jeder Körper
    bekommt die Abweichung nach seiner eigenen Größe (kleine Teile einer großen Baugruppe bleiben erkennbar), höchstens
    die des ganzen Modells. Ergebnis (Netz, größte Abweichung [mm])."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    if diag is None:
        diag = diagonale(form)[0]
    abw_max, winkel = abweichung(diag, stufe)
    punkte, dreiecke, groesste = [], {}, 0.0
    katalog, flaechen = [], {}      # V5: je Dreieck die STEP-Fläche (wie "fk"/"tf" der Messung): Kanten ohne Suche
    for k, teil in enumerate(_teile(form)):
        abw = min(abw_max, abweichung(diagonale(teil)[0], stufe)[0])
        groesste = max(groesste, abw)
        BRepMesh_IncrementalMesh(teil, abw, False, winkel, True)     # parallel: nur Anzeige
        liste = dreiecke.setdefault(f"F{k % TEILFARBEN_N}", [])
        fl = flaechen.setdefault(f"F{k % TEILFARBEN_N}", [])
        ex = TopExp_Explorer(teil, TopAbs_FACE)
        while ex.More():
            f = TopoDS.Face(ex.Current())
            ex.Next()
            ort = TopLoc_Location()
            tri = BRep_Tool.Triangulation_s(f, ort)
            if tri is None:
                continue
            tr = ort.Transformation()
            basis = len(punkte) // 3
            for j in range(1, tri.NbNodes() + 1):
                q = tri.Node(j).Transformed(tr)
                punkte += [round(q.X(), 2), round(q.Y(), 2), round(q.Z(), 2)]
            um = f.Orientation() == TopAbs_REVERSED
            fl += [len(katalog)] * tri.NbTriangles()
            katalog.append(dict(a=_flaechenart(f)))
            for j in range(1, tri.NbTriangles() + 1):
                a, b, c = tri.Triangle(j).Get()
                liste += [basis + a - 1, basis + c - 1, basis + b - 1] if um else \
                    [basis + a - 1, basis + b - 1, basis + c - 1]
    netz = dict(p=punkte, t={k: v for k, v in dreiecke.items() if v}, l={}, vorschau=stufe, **{"global": True})
    if katalog:
        netz["fk"], netz["tf"] = katalog, {k: v for k, v in flaechen.items() if dreiecke.get(k)}
    return netz, groesste


_ARTEN = None


def _flaechenart(f):
    """Art der STEP-Fläche wie im Flächenkatalog der Messung (Ebene, Zylinder, Kegel, Kugel, Torus, Freiform)."""
    global _ARTEN
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    if _ARTEN is None:
        from OCP.GeomAbs import GeomAbs_Cone, GeomAbs_Cylinder, GeomAbs_Plane, GeomAbs_Sphere, GeomAbs_Torus
        _ARTEN = {GeomAbs_Plane: "Ebene", GeomAbs_Cylinder: "Zylinder", GeomAbs_Cone: "Kegel",
                  GeomAbs_Sphere: "Kugel", GeomAbs_Torus: "Torus"}
    try:
        return _ARTEN.get(BRepAdaptor_Surface(f, False).GetType(), "Freiform")
    except Exception:       # noqa: BLE001 – nur Anzeige: unbekannte Fläche = Freiform
        return "Freiform"


def dreiecke_von(netz):
    return sum(len(v) for v in (netz.get("t") or {}).values()) // 3


# ------------------------------------------------------------------ Ablauf
def _melden(**d):
    try:
        print("VORSCHAU " + json.dumps(d, ensure_ascii=False), flush=True)
    except (OSError, ValueError):
        pass


def datei_vorschau(pfad, nr, n, ziel, cache=None, stufen=("grob", "fein"), start=None):
    """Vorschau einer Datei: je Stufe Netz aus dem Speicher oder rechnen, nach ziel schreiben und melden."""
    start = time.monotonic() if start is None else start
    pfad = Path(pfad)
    endung = pfad.suffix.lower()
    if endung not in ENDUNGEN_STEP + ENDUNGEN_IGES:
        _melden(nr=nr, dateien=n, datei=pfad.name, fehler="Vorschau nur für STEP und IGES; das Modell kommt mit der "
                                                           "Messung")
        return
    form = diag = None
    for stufe in stufen:
        try:
            schl = schluessel(pfad, stufe, cache)
        except OSError as e:
            _melden(nr=nr, dateien=n, datei=pfad.name, fehler=f"Datei nicht lesbar: {e}")
            return
        kopf_netz = speicher_laden(cache, schl)
        aus_speicher = kopf_netz is not None
        if kopf_netz is None:
            try:
                if form is None:
                    uhr = time.monotonic()
                    form = lesen(pfad)
                    diag = diagonale(form)[0]
                    lesen_s = time.monotonic() - uhr
                else:
                    lesen_s = 0.0
                uhr = time.monotonic()
                netz, abw = netz_rechnen(form, stufe, diag)
            except Exception as e:      # noqa: BLE001 – Vorschau darf nie mehr als sich selbst stören
                _melden(nr=nr, dateien=n, datei=pfad.name, stufe=stufe, fehler=f"{type(e).__name__}: {e}"[:300])
                return
            d = dreiecke_von(netz)
            if not netz_gueltig(netz):
                _melden(nr=nr, dateien=n, datei=pfad.name, stufe=stufe, fehler="kein darstellbares Netz")
                return
            kopf = dict(verfahren=VERFAHREN, schluessel=schl, stufe=stufe, abweichung_mm=round(abw, 4),
                        dreiecke=d, koerper=_koerper_zahl(form), lesen_s=round(lesen_s, 3),
                        netz_s=round(time.monotonic() - uhr, 3))
            speicher_schreiben(cache, schl, netz, kopf)
        else:
            kopf, netz = kopf_netz
        ausgabe = Path(ziel) / f"{nr:05d}_{stufe}.bin"
        netz_schreiben(ausgabe, netz, kopf)
        _melden(nr=nr, dateien=n, datei=pfad.name, stufe=stufe, netz=str(ausgabe), dreiecke=kopf["dreiecke"],
                koerper=kopf.get("koerper"), s=round(time.monotonic() - start, 3), speicher=aus_speicher,
                abweichung_mm=kopf.get("abweichung_mm"))
        if stufe == "grob" and "fein" in stufen and kopf["dreiecke"] * 8 > FEIN_HOECHSTENS:
            _melden(nr=nr, dateien=n, datei=pfad.name, stufe="fein", ausgelassen=True,
                    fehler="feines Netz ausgelassen (Modell sehr groß, die grobe Vorschau bleibt)")
            return


def _koerper_zahl(form):
    return len(_teile(form)) if form is not None else 0


def _dienst_melden(**d):
    try:
        print("DIENST " + json.dumps(d), flush=True)
    except (OSError, ValueError):
        pass


def dienst(ziel, eingabe=None):
    """Vorschau-Dienst (V6): Aufträge von stdin, bis „ende“ oder Dateiende. Rückgabe 0."""
    Path(ziel).mkdir(parents=True, exist_ok=True)
    from OCP.BRepMesh import BRepMesh_IncrementalMesh  # noqa: F401 – vorwärmen: der erste Auftrag lädt nichts mehr
    from OCP.STEPControl import STEPControl_Reader  # noqa: F401
    _dienst_melden(bereit=True)
    for zeile in eingabe if eingabe is not None else sys.stdin:
        zeile = zeile.strip()
        if not zeile:
            continue
        if zeile == "ende":
            break
        try:
            auftrag = json.loads(zeile)
            nr, pfad = int(auftrag["nr"]), auftrag["datei"]
        except (ValueError, KeyError, TypeError):
            _dienst_melden(fehler="Auftrag nicht lesbar")
            continue
        stufen = tuple(x for x in auftrag.get("stufen") or ("grob", "fein") if x in STUFEN) or ("grob",)
        cache = auftrag.get("cache") or None
        if cache:                       # je Auftrag: der Ordner kann inzwischen geleert worden sein
            try:
                Path(cache).mkdir(parents=True, exist_ok=True)
                stand_schreiben(cache, stand(cache))
            except OSError:
                cache = None
        datei_vorschau(pfad, nr, 1, ziel, cache, stufen, time.monotonic())
        _dienst_melden(fertig=nr)
    return 0


def main(argv):
    """Aufruf aus step_messen.main bei --vorschau (siehe Modulbeschreibung). Rückgabe 0, 2 = Aufruf falsch."""
    import argparse
    ap = argparse.ArgumentParser(description="Schnelle 3D-Vorschau von STEP/IGES-Dateien (nur Darstellung)")
    ap.add_argument("--vorschau", required=True, help="Ordner für die Vorschau-Netze")
    ap.add_argument("--cache", help="Zwischenspeicher-Ordner der Messung (Einträge vorschau_<Schlüssel>)")
    ap.add_argument("--stufen", default="grob,fein", help="Stufen in Reihenfolge (grob, fein)")
    ap.add_argument("--liste", help="Textdatei mit einem Pfad je Zeile")
    ap.add_argument("--dienst", action="store_true", help="offen bleiben und Aufträge von stdin lesen (V6)")
    ap.add_argument("pfade", nargs="*")
    a = ap.parse_args(argv)
    if a.dienst:
        return dienst(a.vorschau)
    pfade = list(a.pfade)
    if a.liste:
        pfade += [z.strip() for z in Path(a.liste).read_text(encoding="utf-8-sig").splitlines() if z.strip()]
    stufen = tuple(s for s in a.stufen.split(",") if s in STUFEN) or ("grob",)
    if not pfade:
        ap.error("keine Datei angegeben")
    Path(a.vorschau).mkdir(parents=True, exist_ok=True)
    if a.cache:
        Path(a.cache).mkdir(parents=True, exist_ok=True)
        stand_schreiben(a.cache, stand(a.cache))     # V3: Programm liest Treffer ohne Prozess
    start = time.monotonic()
    for nr, p in enumerate(pfade, start=1):
        datei_vorschau(p, nr, len(pfade), a.vorschau, a.cache, stufen, start)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
