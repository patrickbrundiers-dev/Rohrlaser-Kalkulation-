"""Heilung beim Einlesen großer STEP-Dateien (C-2026-002 Paket 1b, Patrick 03.12.2026: kompletter Plan freigegeben).

Befund B1-1/B1-2 (docs/entwicklung/KI_BERICHTE/ANALYSEN/A-2026-002_step_import_hardening.md): Der Schnellmodus ab
20 MB wirkte in OpenCascade 8.0.1 nie. Die Werte wurden vor ``ReadFile`` gesetzt, und ``ReadFile`` setzt die Tabelle der
Formheilung zurück. Eine Tabelle mit nur den zwei Schaltern hätte außerdem alle übrigen 52 Standardwerte der Heilung
ersetzt (Toleranzen, alle anderen Reparaturschritte).

Deshalb hier eine gemeinsame Einstellung für Messung (step_geometrie) und 3D-Vorschau (step_vorschau3d):

- nach ``ReadFile`` aufrufen,
- die vollständige Standardtabelle des Lesers (``DE_ShapeFixParameters``, nachgewiesen gleich der Tabelle, die der
  STEP-Leser beim Übertragen selbst anlegt) nehmen und nur die zwei langsamen Prüfungen auf 0 stellen,
- ohne ``DE_ShapeFixParameters`` (ältere OpenCascade-Version) nichts setzen: dann volle Heilung wie bisher, nie eine
  unvollständige Tabelle.

Variante c (Vergleich 03.12.2026: P07 mit sich kreuzender Kontur wurde ohne die zwei Prüfungen anders geheilt, 16
statt 12 Kanten, alle anderen 170 Prüfdateien und eine 26-MB-Datei bitgleich): nach dem schnellen Übertragen prüft
``form_gueltig`` die Form (BRepCheck_Analyzer); ist sie ungültig, liest der Aufrufer mit voller Heilung neu. Gültige
Formen sind die, bei denen die zwei Prüfungen nichts zu reparieren hatten.

Die zwei Prüfungen suchen sich kreuzende Kanten innerhalb einer Fläche; ihr Aufwand wächst quadratisch mit den Kanten
je Fläche (26-MB-Rohr mit 6.000 Bohrungen: Übertragen 131 s mit, 5,5 s ohne). Was tatsächlich lief, liest
step_geometrie.leseprofil aus dem Leser zurück (Paket 1).
"""

GROSS_AB_MB = 20         # Performance-Update P5: ab dieser Dateigröße beim Einlesen ohne die Prüfung auf sich
                        # kreuzende Kanten (wächst quadratisch mit den Kanten einer Fläche: Rohr mit 7.000 Bohrungen über
                        # 80 min, ohne etwa 13 min mit Baugruppenleser). Kleinere Dateien werden wie bisher geheilt.
SCHNELL_OHNE = ("FixShape.FixNonAdjacentIntersectingEdgesMode", "FixShape.FixSelfIntersectionMode")


def schnell_tabelle(gelesen):
    """Vollständige Heilungstabelle (Standardwerte des Lesers) mit den zwei Prüfungen aus, oder None (ältere
    OpenCascade-Version ohne DE_ShapeFixParameters: dann bleibt die volle Heilung). gelesen: STEPControl-Leser NACH
    ReadFile (vorher legt OpenCascade die Tabelle nicht an); seine Tabelle wird dabei auf die Standardwerte gesetzt."""
    try:
        from OCP.DE import DE_ShapeFixParameters
        from OCP.TCollection import TCollection_AsciiString
        gelesen.SetShapeFixParameters(DE_ShapeFixParameters())
        w = gelesen.GetShapeFixParameters()
        if w.Extent() < 10:         # keine vollständige Tabelle: lieber volle Heilung als fehlende Standardwerte
            return None
        for name in SCHNELL_OHNE:
            k = TCollection_AsciiString(name)
            if not w.IsBound(k):
                return None
            w.Bind(k, TCollection_AsciiString("0"))
        return w
    except Exception:  # noqa: BLE001 – ältere OpenCascade-Version: wie bisher
        return None


HEILUNG_ENV = "RL_HEILUNG_MAX_MM"     # nur Messwerkzeuge (Prüfsammlung, E-2): größte Heiltoleranz statt OCCT-Vorgabe 1 mm


def heilgrenze():
    """Heiltoleranz [mm] aus RL_HEILUNG_MAX_MM oder None (= Vorgabe von OpenCascade, wie im Programm). Nur für die
    Messung der Heilungsgrenze (Algorithmus-Audit 11.12.2026, AA-14/E-2: erst an echten Dateien messen); das Programm
    setzt die Variable nie."""
    import os
    try:
        wert = float(os.environ.get(HEILUNG_ENV, "") or "nan")
    except ValueError:
        return None
    return wert if wert > 0 else None


def heilgrenze_einstellen(leser):
    """Mit RL_HEILUNG_MAX_MM: FixShape.MaxTolerance3d der Heilungstabelle aller Leser auf diesen Wert (NACH ReadFile und
    nach schnell_einstellen; die übrigen Werte bleiben, auch die zwei Schalter des Schnellmodus). True, wenn gesetzt.
    Ohne Variable: nichts, wie bisher."""
    wert = heilgrenze()
    if wert is None:
        return False
    alle = list(leser) if isinstance(leser, (list, tuple)) else [leser]
    try:
        from OCP.TCollection import TCollection_AsciiString
        w = alle[-1].GetShapeFixParameters()
        if w.Extent() < 10:
            from OCP.DE import DE_ShapeFixParameters
            alle[-1].SetShapeFixParameters(DE_ShapeFixParameters())
            w = alle[-1].GetShapeFixParameters()
        w.Bind(TCollection_AsciiString("FixShape.MaxTolerance3d"), TCollection_AsciiString(repr(wert)))
        for r in alle:
            r.SetShapeFixParameters(w)
        return True
    except Exception:  # noqa: BLE001 – Messschalter: ohne Wirkung lieber gar nicht als halb
        return False


def form_gueltig(form):
    """True, wenn die übertragene Form gültig ist (BRepCheck_Analyzer, auch sich kreuzende Kanten einer Fläche).
    26-MB-Rohr mit 6.000 Bohrungen: etwa 9 s gegen 137 s gesparte Heilung. Fehler beim Prüfen gelten als ungültig."""
    try:
        from OCP.BRepCheck import BRepCheck_Analyzer
        return form is not None and not form.IsNull() and BRepCheck_Analyzer(form).IsValid()
    except Exception:  # noqa: BLE001 – im Zweifel voll heilen
        return False


def schnell_einstellen(leser, pfad):
    """Große Datei (ab GROSS_AB_MB) ohne die zwei langsamen Prüfungen übertragen. leser: Reader oder Liste
    (STEPCAFControl und sein STEPControl, der STEPControl-Leser zuletzt). NACH ReadFile aufrufen (ReadFile setzt die
    Tabelle zurück). True, wenn die Tabelle gesetzt wurde."""
    from pathlib import Path
    try:
        if Path(pfad).stat().st_size < GROSS_AB_MB * 1e6:
            return False
    except OSError:
        return False
    alle = list(leser) if isinstance(leser, (list, tuple)) else [leser]
    w = schnell_tabelle(alle[-1])
    if w is None:
        return False
    try:
        for r in alle:
            r.SetShapeFixParameters(w)
        return True
    except Exception:  # noqa: BLE001
        return False
