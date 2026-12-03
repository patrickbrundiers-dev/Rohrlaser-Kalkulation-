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
