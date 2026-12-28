"""Gemeinsame Gestaltungswerte für Oberfläche (stil.py) und PDF-Ausgaben (pdf.py): Farben, Schriftstufen, Abstände.

Nur Konstanten, keine Logik. Eine Farbe wird hier einmal festgelegt und gilt in Programm und Dokumenten gleich."""

# Farben
AKZENT = "#1F4E78"          # Dunkelblau: Titel, Linien unter Tabellenköpfen, Hauptknöpfe
AKZENT_DUNKEL = "#183E60"
TEXT = "#1F2937"
WEISS = "#FFFFFF"           # Schrift auf Akzentflächen, weiße Flächen (UI 3.0 U1: statt fester Werte im Code)
TEXT_GRAU = "#5F6B7A"       # Nebentext, Bezeichnungen über Werten, Hinweise
LINIE = "#E3E7EC"           # feine Linien zwischen Tabellenzeilen
RAHMEN = "#D5DBE3"
FLAECHE = "#F5F7FA"         # zurückhaltende Hinterlegung (Kennzahlen, Staffeln)
BLAU_FLAECHE = "#DDEBF7"    # Hervorhebung (Summe, Verkaufspreis)

# Statusfarben (Text, Fläche)
ROT, ROT_FLAECHE = "#B42318", "#FDECEA"
GELB_TEXT, GELB_FLAECHE = "#7A5A00", "#FFF4CE"
ORANGE = "#B35C00"
ORANGE_FLAECHE = "#FCE4D6"   # knapp / hoch ausgelastet (Auslastung, Lückenplan Paket 5: blau / orange / rot)
GRUEN, GRUEN_FLAECHE = "#1E6B34", "#E3F4E8"

# PDF-Schriftstufen [pt]: Titel, Abschnitt, Text, Tabelle, klein (Fußzeile, Bezeichnungen); kleiner als KLEIN nie
PDF_TITEL, PDF_ABSCHNITT, PDF_TEXT, PDF_TABELLE, PDF_KLEIN = 14, 10.5, 9, 8.5, 7.5

# Oberfläche (UI-Modernisierung U7, 13.11.2026): Werte der Seitenleiste und Abstände; stil.py nutzt dieselben
# Farbwerte im Stylesheet (Prüfung: tests/test_design_werte.py)
NAVIGATION = "#1B2735"              # Seitenleiste links
NAVIGATION_HOVER = "#26354A"
NAVIGATION_GEWAEHLT = "#2C3E55"
NAVIGATION_MARKE = "#6FA8DC"        # Strich links am gewählten Eintrag
NAVIGATION_TEXT = "#C8D2DE"         # Symbole und Text auf der dunklen Leiste
NAVIGATION_GRUPPE = "#8593A4"       # Gruppentitel (Arbeiten, Auftrag, Pflege)
HAUPTKNOPF_DUNKEL = "#2F6CA8"       # Hauptknöpfe im Dunkelmodus
ABSTAND_KLEIN, ABSTAND, ABSTAND_GROSS = 6, 10, 16       # px zwischen Feldern, Karten, Abschnitten
# UI 3.0 (Paket U1, 16.12.2026): Abstandsstufen für neue Layouts; neue Oberflächen nehmen nur diese Werte
ABSTAENDE = (4, 8, 12, 16, 24)
FOKUS = "#2F6CA8"                   # sichtbarer Fokusrahmen (Tastaturbedienung)
ZEILENHOEHE = 26                                        # px je Tabellenzeile (bausteine.moderne_tabelle)

# Designsystem „Klar“ (UI/UX Next Level, Freigabe Patrick 26.11.2026, Variante A): eine Stelle für Flächen, Ecken,
# Größen und Schriftstufen der Oberfläche. stil.py baut daraus das Stylesheet, bausteine.py die Bausteine (Seitenkopf,
# Karte, Kennzahl, Status-Chip, Hinweisband). Neue Oberflächen nehmen nur diese Werte (Prüfung: test_bausteine.py).
ARBEITSFLAECHE = "#F2F4F7"          # Grund hinter Karten und Tabellen, leicht bläulich
KARTE = "#FFFFFF"
KARTE_RAHMEN = "#E3E7EC"
EINGABE_RAHMEN = "#C5CCD6"
AKZENT_FLAECHE = "#EAF1F8"          # Auswahl, gewählter Reiter-Chip, Info-Chip
AUSWAHL = "#DCE9F8"                 # gewählte Tabellenzeile
NEUTRAL_FLAECHE = "#EEF1F4"         # neutraler Chip (Entwurf, Zähler)
TABELLENKOPF = "#F7F9FB"
ECKE, ECKE_KARTE = 6, 8             # px Eckenradius Knöpfe/Eingaben bzw. Karten
CHIP_ECKE = 10
# Schriftstufen der Oberfläche [px bei 100 %]: Seitentitel, Abschnitt, Text, Nebentext; Kennzahl groß
UI_TITEL, UI_ABSCHNITT, UI_TEXT, UI_KLEIN, UI_KENNZAHL = 20, 15, 13, 12, 22
# Status-Chips: Stufe -> (Schrift, Fläche, Zeichen). Status nie nur über die Farbe (Zeichen ✓ ! ✕ i)
CHIPS = {
    "ok": (GRUEN, GRUEN_FLAECHE, "✓"),
    "warnung": (GELB_TEXT, GELB_FLAECHE, "!"),
    "fehler": (ROT, ROT_FLAECHE, "✕"),
    "info": (AKZENT, AKZENT_FLAECHE, "i"),
    "neutral": (TEXT_GRAU, NEUTRAL_FLAECHE, ""),
}

# Entwurf 4 „Premium Kalkulation“ (Patrick 27.12.2026, UI-M1): Verkaufspreis dezent grün, Gewinn und Marge grün wenn
# positiv (rot wenn negativ), Karten mit zurückhaltendem Schatten. Nur vorhandene Farben, damit Dunkel und Hoher Kontrast
# ohne neue Umsetzung gelten.
VK_TEXT, VK_FLAECHE, VK_RAHMEN = GRUEN, GRUEN_FLAECHE, "#B7DFC3"
PLUS_TEXT, MINUS_TEXT = GRUEN, ROT
# Karten, Kennzahlleisten, Kopf- und Detailbereiche: Schatten als etwas dunklere Unterkante im Stylesheet (kein
# Grafikeffekt: der würde Tabellen und 3D-Ansichten in Karten bei jedem Neuzeichnen als Bild rendern)
KARTE_KANTE = RAHMEN
# Kennzahl-Kacheln (nur Beschriftungen): echter weicher Schatten [px Unschärfe, px Versatz nach unten, Deckung 0-255]
SCHATTEN_UNSCHAERFE, SCHATTEN_VERSATZ, SCHATTEN_DECKUNG = 14, 2, 26
# Einheitliche Höhe der Eingabefelder (Textfeld, Auswahl, Zahlenfeld) je Dichte [px]; kompakt ohne Vorgabe (Zellen-
# Editoren in 18-px-Zeilen)
EINGABE_HOEHE = {"normal": 20, "komfortabel": 26}
# Entwurf 4 (UI-M3): Anteil der 3D-Ansicht an der Höhe der Editor-Mitte (Rohr-Editor, Satz in 3D, Baugruppe)
EDITOR_ANSICHT_ANTEIL = 0.62

# Preisbalken der Kalkulation (UI Next Level Phase 3): Kostengruppen von dunkel (Material) nach hell, Gewinn grün
PREIS_BALKEN = ("#1F4E78", "#2E6DA4", "#5B8FC7", "#8DB3DC", "#A6C2E0", "#BCCAD9", "#9AA7B6", "#C5CCD6")
PREIS_BALKEN_GEWINN = ("#2E8B4A", "#8CCB9E")       # Gewinn, Skonto/Rundung

# Zeichenfarben (UI 3.0 U11): Farben, die beim Zeichnen von Skizzen, Stangen-, Nesting- und 3D-Bildern sowie in PDFs
# entstehen. Einmal hier festgelegt statt als Wert im Code; Bedeutung steht am Ort der Verwendung (Legende, Kommentar).
# Dunkelmodus über stil.farbe() / stil.farbe_fest().
Z_GRAU_STANGE = "#EDEDED"    # Rohstange (Grund)
Z_GRAU_HELL = "#A6A6A6"      # Endbeschnitt am Stangenanfang
Z_GRAU = "#7F7F7F"           # Hilfslinien, Greiferrest im PDF
Z_GRAU_DUNKEL = "#595959"    # Maßlinien und Maßtext
Z_SCHIEFER = "#3C4650"       # Schnittfuge, Körperkanten
Z_SCHWARZ = "#202020"        # dunkler Umriss, Schrift auf hellen Zeichenflächen
Z_ROSA = "#E06666"           # Greiferrest am Stangenende
Z_ROT_HELL = "#E15759"       # Verschnitt, Innenkonturen im 3D
Z_ROT = "#D0021B"            # rote Markierung (Schnitt, Achtung)
Z_ROT_DUNKEL = "#C62828"     # Fehler- und Konfliktlinie
Z_GRUEN_HELL = "#A5D6A7"     # verwertbarer Rest
Z_GRUEN = "#2E7D32"          # Gravur, Biegelinien, „korrekt“
Z_GELB = "#F2C200"           # unsicher / über Grenze (gelb in 2D und 3D)
Z_BLAU = "#4E79A7"           # Teil ohne eigene Farbe
Z_DUNKELBLAU = "#1F3864"     # Rohrkörper in Skizze und 3D
Z_VERSCHNEIDUNG = "#8E44AD"  # Verschneidung mit einem Nachbarrohr des Satzes (Abwicklung, gestrichelt)
