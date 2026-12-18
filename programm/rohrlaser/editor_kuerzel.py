"""Gemeinsame Tastenkürzel aller Editoren (UI 3.0 U6, 16.12.2026): Rohr (Schneidweg-Rechner), Blech, Schweißbaugruppe
und Satz in 3D bedienen sich gleich. Ohne Qt: die Tabelle speist die Kürzel-Übersicht (Strg+F1, tastatur.UEBERSICHT)
und test_editoren_u6, die Editoren legen die Kürzel selbst an (teile_editor/editor_arbeitsbereich, gruppen_rahmen,
bg_verlauf, ansicht3d). Der Rahmengenerator 2.0 (Konstruktion) hat eigene Kürzel und bleibt außen vor.
"""

WO = "alle Editoren (Rohr, Blech, Baugruppe, Satz in 3D)"
WO_TEIL = "Rohr- und Blech-Editor"

# (Taste, Wirkung, Wo, Tastenfolge für QKeySequence oder None, wenn nur im 3D über keyPressEvent)
GEMEINSAM = (
    ("Strg+Z", "Rückgängig: letzten Schritt im Editor zurücknehmen", WO, "Ctrl+Z"),
    ("Strg+Y", "Wiederholen: zurückgenommenen Schritt wiederholen (Baugruppe/Satz: sobald es 3D-Daten gibt)", WO,
     "Ctrl+Y"),
    ("Strg+1", "Linke Seite (Merkmale bzw. Struktur) ein- oder ausblenden", WO, "Ctrl+1"),
    ("Strg+2", "Rechte Seite (Eigenschaften bzw. Ergebnis) ein- oder ausblenden", WO, "Ctrl+2"),
    ("F", "Ganzes Modell einpassen (Maus bzw. Fokus im 3D)", WO, None),
    ("1–6 / 0", "Ansicht Vorn, Hinten, Oben, Unten, Ende A, Ende B / Isometrie (im 3D)", WO, None),
)
TEILE = (
    ("Entf", "Gewählte Kontur löschen", WO_TEIL, "Del"),
    ("Strg+D", "Gewählte Kontur duplizieren", WO_TEIL, "Ctrl+D"),
    ("V / S / M / W", "Werkzeug Verschieben, Auswahl, Messen, Winkel (im 3D)", WO_TEIL, None),
)


def uebersicht():
    """Zeilen (Taste, Wirkung, Wo) für die Kürzel-Übersicht."""
    return [(t, w, o) for t, w, o, _ in GEMEINSAM + TEILE]


def pflicht(art):
    """Tastenfolgen, die ein Editor als Kürzel angelegt haben muss: art "teil" (Rohr/Blech) oder "gruppe"
    (Baugruppe/Satz in 3D; Strg+Y legt bg_verlauf erst mit 3D-Daten an)."""
    folgen = [f for _, _, _, f in GEMEINSAM if f]
    if art == "teil":
        return folgen + [f for _, _, _, f in TEILE if f]
    return [f for f in folgen if f != "Ctrl+Y"]
