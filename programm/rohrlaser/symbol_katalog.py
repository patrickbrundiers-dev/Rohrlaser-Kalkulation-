"""Symbolkatalog (Icon-Design, Auftrag 11.12.2026): Symbol-ID → Motiv und SVG-Pfad, Menütext → Symbol-ID.

Ergänzt symbole.PFADE (Raster 24 × 24, Strichstärke 2, runde Enden, ohne Füllung; Farbe aus dem Theme). Zuordnung:
  1. Aktions-ID (aktionen.AKTIONEN[...].symbol) bzw. Eigenschaft "symbol" an einer QAction/einem Knopf,
  2. sonst der normalisierte Text (schluessel) in MENUE_SYMBOL (Fallback für Menüs, Kontextmenüs, Knopfmenüs),
  3. AUSNAHMEN: bewusst ohne Symbol (Umschalter mit Häkchen, Filter-Chips mit Zähler, Spaltenauswahl).
Gleiche Funktion = gleiches Symbol überall; unterschiedliche Funktionen bekommen eigene Motive (tests/test_symbol_katalog.py).
Eigene Zeichnungen, keine fremden Iconsätze, keine externen Dateien.
"""
import re

# Symbol-ID: (Motiv, SVG-Inhalt)
NEU = {
    "angebot_neu": ("Angebotsdokument mit Plus",
            "<path d='M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5'/><path d='M13 3l5 5v3'/>"
            "<path d='M18 14v6M15 17h6'/>"),
    "angebot_aus_step": ("3D-Körper mit Plus (neues Angebot aus STEP)",
            "<path d='M10 2.5l6.5 3.7v5.3M3.5 6.2v7.6L10 17.5'/>"
            "<path d='M10 10l6.5-3.8M10 10L3.5 6.2M10 10v7.5M10 2.5L3.5 6.2'/><path d='M18 14v6M15 17h6'/>"),
    "angebot_versenden": ("Papierflieger (Angebot/Stufe per E-Mail senden)",
            "<path d='M21 3L10 14'/><path d='M21 3l-6.5 18-4.5-7-7-4.5z'/>"),
    "angebot_pdf": ("Dokument mit Euro-Zeichen (Angebots-PDF für den Kunden)",
            "<path d='M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5'/><path d='M13 3l5 5v3'/>"
            "<path d='M21.5 14.2a3 3 0 1 0 0 5.6M15 16.2h4.5M15 18h4.5'/>"),
    "kalkulation": ("Taschenrechner (Kalkulation)",
            "<rect x='5' y='3' width='14' height='18' rx='2'/><path d='M8.5 7h7v3h-7z'/>"
            "<path d='M8.5 14h.01M12 14h.01M15.5 14h.01M8.5 17.5h.01M12 17.5h.01M15.5 17.5h.01'/>"),
    "kalkulation_pdf": ("Dokument mit Taschenrechner (interne Kalkulation)",
            "<path d='M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5'/><path d='M13 3l5 5v3'/>"
            "<rect x='14' y='12' width='8' height='10' rx='1.5'/>"
            "<path d='M16.5 15h3M16.5 18.5h.01M19.5 18.5h.01'/>"),
    "werkstatt_pdf": ("Dokument mit Schraubenschlüssel (Werkstattpapiere)",
            "<path d='M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5'/><path d='M13 3l5 5v3'/>"
            "<path d='M20.5 12.8a2.6 2.6 0 0 0-3.2 3.3L14 19.4l1.6 1.6 3.3-3.3a2.6 2.6 0 0 0 3.3-3.2l-1.3 1.3"
            "-1.5-.4-.4-1.5z'/>"),
    "auftragsbestaetigung": ("Dokument mit Haken",
            "<path d='M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5'/><path d='M13 3l5 5v3'/>"
            "<path d='M14.5 17.5l2.5 2.5 5-5.5'/>"),
    "etikett": ("Etikett mit Code-Feld (Etiketten mit QR-Code)",
            "<rect x='3' y='6' width='18' height='12' rx='2'/><path d='M7 10h3v4H7zM13 10h4M13 14h4'/>"),
    "palette": ("Palette mit Ladung (Paletten-/Begleitschein, Verladen)",
            "<rect x='5' y='5' width='14' height='10' rx='1'/>"
            "<path d='M3 15h18M3 20h18M5 15v5M12 15v5M19 15v5'/>"),
    "lieferschein": ("Dokument mit Paket",
            "<path d='M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5'/><path d='M13 3l5 5v3'/>"
            "<rect x='14' y='13' width='8' height='8' rx='1'/><path d='M14 16h8M18 13v3'/>"),
    "pruefplan": ("Messschieber mit Haken (Prüfplan/Messprotokoll)",
            "<path d='M4 3v18M4 3h15v4H8v5'/><path d='M12 16l2.5 2.5L20 13'/>"),
    "angebotsakte": ("Ordner mit Textzeilen (Angebotsdokument/Akte)",
            "<path d='M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z'/>"
            "<path d='M8 12h8M8 15h5'/>"),
    "export": ("Dokument mit ausgehendem Pfeil",
            "<path d='M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5'/><path d='M13 3l5 5v3'/>"
            "<path d='M14 17h8M19 14l3 3-3 3'/>"),
    "import": ("Dokument mit eingehendem Pfeil",
            "<path d='M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5'/><path d='M13 3l5 5v3'/>"
            "<path d='M22 17h-8M17 14l-3 3 3 3'/>"),
    "fassung": ("Dokumentstapel mit Versionsstrich (neue Fassung)",
            "<path d='M8 3h9l3 3v12'/><path d='M14 7H5v14h11V9z'/><path d='M8 13h5M8 17h3'/>"),
    "freigeben": ("Stempel (Freigabe durch Admin)",
            "<path d='M9 3h6l-1 7h-4z'/><path d='M5 14h14v3H5zM4 21h16'/>"),
    "reklamation": ("Dokument mit Ausrufezeichen",
            "<path d='M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5'/><path d='M13 3l5 5v3'/>"
            "<path d='M18 13v4.5M18 20.5h.01'/>"),
    "bild": ("Bild (Teilebilder, Bild wählen, Nachzeichnen)",
            "<rect x='3' y='4' width='18' height='16' rx='2'/><circle cx='9' cy='10' r='2'/>"
            "<path d='M21 16l-5-5-9 9'/>"),
    "nachkalkulation": ("Soll (gestrichelt) gegen Ist (Balken)",
            "<path d='M3 21h18'/><rect x='5' y='8' width='5' height='13' stroke-dasharray='2 2'/>"
            "<rect x='14' y='4' width='5' height='17'/>"),
    "schnellpreis": ("Preisschild mit Blitz",
            "<path d='M3 11V4h7l8 8-7 7z'/><circle cx='6.5' cy='7.5' r='1'/><path d='M19 13l-3 4h3l-2 4'/>"),
    "preis": ("Preisschild (Lieferantenpreis, Materialpreis)",
            "<path d='M3 12V4h8l10 10-8 8z'/><circle cx='7.5' cy='8.5' r='1.5'/>"),
    "preis_aktualisieren": ("Preisschild mit Kreispfeil (Online-/Materialpreise holen)",
            "<path d='M3 11V4h7l6 6'/><circle cx='6.5' cy='7.5' r='1'/><path d='M3 11l7 7'/>"
            "<path d='M22 17a4.5 4.5 0 1 1-1.3-3.2'/><path d='M22 12.5V15h-2.5'/>"),
    "alternative": ("Verzweigung in Varianten (Alternativpositionen, Varianten A–E)",
            "<circle cx='12' cy='19' r='2'/><circle cx='6' cy='5' r='2'/><circle cx='18' cy='5' r='2'/>"
            "<path d='M12 17v-4M12 13L6 7M12 13l6-6'/>"),
    "staffel_neu": ("Gestufte Balken mit Plus",
            "<path d='M4 20V12M9 20V6M3 20h11'/><path d='M18 9v6M15 12h6'/>"),
    "vergleich": ("Waage (vergleichen: Angebote, Varianten, Lieferanten)",
            "<path d='M12 3v18M7 21h10M5 7h14'/><path d='M5 7l-3 6a3 3 0 0 0 6 0zM19 7l-3 6a3 3 0 0 0 6 0z'/>"),
    "preiskurve": ("Preis über Menge (Preisleiter)",
            "<path d='M3 3v18h18'/><path d='M6 6c2.5 0 4 9 14 10'/>"),
    "kostentreiber": ("Tortendiagramm mit herausgelöstem Stück",
            "<path d='M11 4a8 8 0 1 0 8 8h-8z'/><path d='M14 2.5a8 8 0 0 1 6.5 6.5H14z'/>"),
    "regler": ("Schieberegler (Preis-Simulator, was wäre wenn)",
            "<path d='M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1'/><circle cx='15' cy='6' r='2'/>"
            "<circle cx='9' cy='12' r='2'/><circle cx='17' cy='18' r='2'/>"),
    "position_neu": ("Rohrstück mit Plus (Position/Bauteil hinzufügen)",
            "<ellipse cx='5.5' cy='9' rx='2' ry='4'/><path d='M5.5 5h9M5.5 13h9'/>"
            "<path d='M14.5 5a2 4 0 0 1 0 8'/><path d='M18 14v6M15 17h6'/>"),
    "position_bearbeiten": ("Rohrstück mit Stift (Bauteil-Editor)",
            "<ellipse cx='5.5' cy='9' rx='2' ry='4'/><path d='M5.5 5h9M5.5 13h9'/>"
            "<path d='M14.5 5a2 4 0 0 1 0 8'/><path d='M14 21h2l6-6-2-2-6 6z'/>"),
    "position_duplizieren": ("Zwei versetzte Rohrstücke",
            "<ellipse cx='5' cy='8' rx='1.7' ry='3.5'/><path d='M5 4.5h8M5 11.5h4'/>"
            "<path d='M13 4.5a1.7 3.5 0 0 1 1.5 2'/><ellipse cx='10' cy='16' rx='1.7' ry='3.5'/>"
            "<path d='M10 12.5h9M10 19.5h9'/><path d='M19 12.5a1.7 3.5 0 0 1 0 7'/>"),
    "teilefamilie": ("Drei Stangen verschiedener Länge",
            "<rect x='3' y='4' width='10' height='4' rx='1'/>"
            "<rect x='3' y='10' width='18' height='4' rx='1'/>"
            "<rect x='3' y='16' width='14' height='4' rx='1'/>"),
    "schnittplan": ("Stange mit Schnittlinien (Schnittplan/-schema, Füllteile)",
            "<rect x='2' y='8' width='20' height='8' rx='1'/>"
            "<path d='M8 8v8M13 8v8M18 8v8' stroke-dasharray='2 2'/>"),
    "reststueck": ("Gekürzte Stange mit abgesetztem Rest",
            "<rect x='2' y='9' width='13' height='6' rx='1'/>"
            "<rect x='18' y='9' width='4' height='6' rx='1' stroke-dasharray='2 1.5'/>"),
    "rohr_teilen": ("Rohr mit Trennfuge",
            "<rect x='2' y='9' width='8' height='6' rx='1'/><rect x='14' y='9' width='8' height='6' rx='1'/>"
            "<path d='M12 4v16' stroke-dasharray='2 2'/>"),
    "nesting": ("Platzsparend angeordnete Teile (Packvorschlag, Nesting)",
            "<rect x='3' y='3' width='8' height='8' rx='1'/><rect x='13' y='3' width='8' height='5' rx='1'/>"
            "<rect x='13' y='10' width='8' height='11' rx='1'/>"
            "<rect x='3' y='13' width='8' height='8' rx='1'/>"),
    "maschine": ("Laserkopf über Rohr (Maschine, Übergabe an CAM)",
            "<path d='M9 3h6v5l-3 3-3-3z'/><path d='M12 11v3' stroke-dasharray='1 1.5'/>"
            "<rect x='3' y='16' width='18' height='5' rx='2.5'/>"),
    "auslastung": ("Kalender mit Belegungsbalken (Maschinenauslastung)",
            "<rect x='3' y='4' width='18' height='17' rx='2'/><path d='M3 9h18M8 2v4M16 2v4'/>"
            "<path d='M7 13h6M7 17h10'/>"),
    "schneidweg": ("Kontur mit Laserpunkt (Schneidweg/Schneidfolge)",
            "<path d='M4 19c2-7 5-1 8-6s5-6 6-8'/><circle cx='19' cy='4' r='1.5'/>"),
    "schweissbaugruppe": ("Rohre im Winkel mit Schweißraupe",
            "<path d='M4 3h5v12h12v5H4z'/><path d='M9 10c1.8 0 2.5.7 2.5 2.5S12.2 15 14 15'/>"),
    "schweissnaht": ("Kehlnaht-Dreieck auf Bezugslinie (Schweißnaht, Schweißen)",
            "<path d='M3 19h18'/><path d='M8 19v-8l8 8'/>"),
    "satz": ("Zwei Teile mit Verbindung (Satz)",
            "<rect x='3' y='3' width='8' height='8' rx='1'/>"
            "<rect x='13' y='13' width='8' height='8' rx='1'/><path d='M11 7h4a2 2 0 0 1 2 2v4'/>"),
    "blech": ("Blechtafel mit Ausschnitten",
            "<rect x='3' y='5' width='18' height='14' rx='1'/><circle cx='8' cy='10' r='1.5'/>"
            "<path d='M13 14h4'/>"),
    "drehteil": ("Drehkontur einer Welle",
            "<path d='M2 12h2M20 12h2'/><path d='M4 8h4V6h8v2h4v8h-4v2H8v-2H4z'/>"),
    "fraesen": ("Schaftfräser",
            "<path d='M10 3h4v6h-4z'/><path d='M10 9l-.5 10L12 21l2.5-2 -.5-10'/>"
            "<path d='M10 13l4-2M10 17l4-2'/>"),
    "gewinde": ("Schraube mit Gewindegängen",
            "<path d='M3 9h4v6H3z'/><path d='M7 10h14M7 14h14'/><path d='M9 10l2 4M13 10l2 4M17 10l2 4'/>"),
    "normteil": ("Mutter mit Bohrung (Normteile, Einniet-/Einpressmuttern, Stopfen)",
            "<path d='M7.5 4h9l4.5 8-4.5 8h-9L3 12z'/><circle cx='12' cy='12' r='3.5'/>"),
    "oberflaeche": ("Platte mit Tropfen (Beschichtung, Trennmittel)",
            "<rect x='3' y='15' width='18' height='5' rx='1'/>"
            "<path d='M8 4c-1.5 2.2-2 3.3-2 4.2a2 2 0 0 0 4 0c0-.9-.5-2-2-4.2zM16 6c-1.5 2.2-2 3.3-2 4.2a2 2 "
            "0 0 0 4 0c0-.9-.5-2-2-4.2z'/>"),
    "werkstoff": ("Gestapelte Barren (Werkstoffe)",
            "<path d='M3 19l2.5-6h13L21 19z'/><path d='M7.5 13l1.5-5h6l1.5 5'/>"),
    "materialanfrage": ("Rohrquerschnitt mit Sprechblase",
            "<rect x='3' y='10' width='10' height='10' rx='1.5'/>"
            "<rect x='6' y='13' width='4' height='4' rx='.5'/><path d='M14 3h8v6h-4l-3 2.5V9h-1z'/>"),
    "stueckliste": ("Baumstruktur (Stückliste je Satz/Baugruppe)",
            "<path d='M5 4v14M5 8h5M5 16h5'/><rect x='12' y='6' width='9' height='4' rx='1'/>"
            "<rect x='12' y='14' width='9' height='4' rx='1'/>"),
    "stueckzahl": ("Raute/Nummernzeichen (Stückzahl ändern)",
            "<path d='M10 4L8 20M16 4l-2 16M5 9h15M4 15h15'/>"),
    "art_aendern": ("Gegenläufige Pfeile (Art ändern/umwandeln)",
            "<path d='M4 8h14M14 4l4 4-4 4M20 16H6M10 12l-4 4 4 4'/>"),
    "anfragen": ("Posteingang mit Pfeil (Anfragen)",
            "<path d='M3 14h5l2 3h4l2-3h5'/><path d='M3 14l2.5-8h3M21 14l-2.5-8h-3M3 14v6h18v-6'/>"
            "<path d='M12 3v8M9 8l3 3 3-3'/>"),
    "austausch": ("Zwei Dokumente mit Wechselpfeilen (Austauschordner)",
            "<rect x='3' y='3' width='8' height='10' rx='1'/>"
            "<rect x='13' y='11' width='8' height='10' rx='1'/>"
            "<path d='M14 3h3a3 3 0 0 1 3 3v2M18 6l2 2 2-2M10 21H7a3 3 0 0 1-3-3v-2M6 18l-2-2-2 2'/>"),
    "rahmenauftrag": ("Klemmbrett mit Kreislauf (Rahmenauftrag/Abrufe)",
            "<rect x='5' y='4' width='14' height='17' rx='2'/><path d='M9 4V3h6v1'/>"
            "<path d='M15.5 13.5a3.5 3.5 0 1 1-1-2.5M15.5 9.5v2h-2'/>"),
    "produktion": ("Laufband mit Werkstücken (Produktion)",
            "<rect x='3' y='15' width='18' height='5' rx='2.5'/>"
            "<path d='M7.5 17.5h.01M12 17.5h.01M16.5 17.5h.01'/>"
            "<rect x='6' y='6' width='5' height='6' rx='1'/><rect x='13' y='8' width='5' height='4' rx='1'/>"),
    "versand": ("Paket mit Pfeil (Versand)",
            "<rect x='3' y='8' width='12' height='12' rx='1'/><path d='M3 12h12M9 8v4'/>"
            "<path d='M17 14h4M19 11.5l2.5 2.5-2.5 2.5'/>"),
    "fracht": ("LKW (Frachtkosten) – bisheriges Versand-Motiv",
            "<path d='M2 6h12v11H2zM14 10h4l4 4v3h-8'/><circle cx='6' cy='18.5' r='1.8'/>"
            "<circle cx='17.5' cy='18.5' r='1.8'/>"),
    "uebergeben": ("Person mit Pfeil (an Kollegen/in Auftrag übergeben)",
            "<circle cx='8' cy='7' r='3.5'/><path d='M2 20c.7-3.5 3-5.5 6-5.5'/>"
            "<path d='M12 16h9M18 12.5l3.5 3.5-3.5 3.5'/>"),
    "nachfassen": ("Sprechblase (Nachfassen beim Kunden)",
            "<path d='M4 5h16v11H9l-5 4z'/><path d='M8 10h8'/>"),
    "rueckfrage": ("Sprechblase mit Fragezeichen",
            "<path d='M4 5h16v11H9l-5 4z'/><path d='M10 9a2 2 0 1 1 2.5 1.9c-.3.1-.5.4-.5.8M12 13.5h.01'/>"),
    "notiz": ("Notizzettel mit Eselsohr (Notiz an Kollegen)",
            "<path d='M4 4h16v11l-5 5H4z'/><path d='M15 20v-5h5'/>"),
    "wiedervorlage": ("Kalender mit Uhr",
            "<rect x='3' y='4' width='13' height='13' rx='2'/><path d='M3 8h13M7 2v3M12 2v3'/>"
            "<circle cx='17' cy='17' r='4.5'/><path d='M17 15v2l1.3 1.3'/>"),
    "kalender": ("Kalender (Lieferdatum, Abwesenheit)",
            "<rect x='3' y='5' width='18' height='16' rx='2'/><path d='M3 10h18M8 3v4M16 3v4'/>"
            "<path d='M8 15h.01M12 15h.01M16 15h.01'/>"),
    "loesen": ("Getrennte Kettenglieder (Angebot lösen)",
            "<path d='M9 15l-2 2a3 3 0 0 1-4-4l2-2M15 9l2-2a3 3 0 0 1 4 4l-2 2'/>"
            "<path d='M8 4v3M4 8h3M16 20v-3M20 16h-3'/>"),
    "ablage": ("Ordner mit Kettenglied (Dokumentenablage/ERP-Verknüpfung)",
            "<path d='M3 17V7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v2'/><path d='M3 17a2 2 0 0 0 2 2h5'/>"
            "<path d='M15 19h-1a2 2 0 0 1 0-4h1M19 15h1a2 2 0 0 1 0 4h-1M16 17h3'/>"),
    "archiv": ("Archivkiste",
            "<rect x='3' y='4' width='18' height='5' rx='1'/>"
            "<path d='M5 9v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V9M10 13h4'/>"),
    "bearbeiten": ("Stift",
            "<path d='M4 20h4L19 9l-4-4L4 16z'/><path d='M13.5 6.5l4 4'/>"),
    "aktualisieren": ("Einzelner Kreispfeil",
            "<path d='M20 12a8 8 0 1 1-2.3-5.7L20 8.5'/><path d='M20 3.5v5h-5'/>"),
    "filter": ("Trichter",
            "<path d='M3 4h18l-7 9v6l-4 2v-8z'/>"),
    "favorit": ("Stern (ersetzt ★/☆-Zeichen)",
            "<path d='M12 3l2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3 6.4 20.2l1.1-6.2L3 9.6l6.2-.9z'/>"),
    "pruefen": ("Lupe mit Haken (prüfen, Angebots-Check)",
            "<circle cx='10.5' cy='10.5' r='7'/><path d='M21 21l-5.5-5.5M7.5 10.5l2 2 4-4'/>"),
    "checkliste": ("Liste mit Haken (Prüfregeln, Verladeliste)",
            "<path d='M10 6h11M10 12h11M10 18h11'/>"
            "<path d='M3 6l1.5 1.5L7 5M3 12l1.5 1.5L7 11M3 18l1.5 1.5L7 17'/>"),
    "protokoll": ("Liste mit Uhr (Verlauf, Protokoll, Historie)",
            "<path d='M4 6h9M4 11h7M4 16h5'/><circle cx='17' cy='15' r='5'/><path d='M17 13v2l1.5 1'/>"),
    "tabelle": ("Tabelle",
            "<rect x='3' y='4' width='18' height='16' rx='2'/><path d='M3 9h18M3 14h18M9 4v16'/>"),
    "schliessen": ("Kreuz",
            "<path d='M6 6l12 12M18 6L6 18'/>"),
    "ausschneiden": ("Schere",
            "<circle cx='6' cy='7' r='3'/><circle cx='6' cy='17' r='3'/>"
            "<path d='M8.5 8.5L20 19M8.5 15.5L20 5'/>"),
    "einfuegen": ("Klemmbrett mit Pfeil nach unten",
            "<rect x='5' y='4' width='14' height='17' rx='2'/><path d='M9 4V3h6v1M12 9v7M9 13l3 3 3-3'/>"),
    "nach_oben": ("Pfeil nach oben",
            "<path d='M12 19V5M6 11l6-6 6 6'/>"),
    "nach_unten": ("Pfeil nach unten",
            "<path d='M12 5v14M6 13l6 6 6-6'/>"),
    "naechster_punkt": ("Pfeil zum Punkt (nächster offener Punkt, zur Position)",
            "<path d='M3 12h12M11 8l4 4-4 4'/><circle cx='19' cy='12' r='2'/>"),
    "hochladen": ("Pfeil aus der Ablage nach oben",
            "<path d='M12 20V8M7 13l5-5 5 5'/><path d='M4 7V4h16v3'/>"),
    "glocke": ("Glocke (Benachrichtigungen)",
            "<path d='M6 16v-5a6 6 0 0 1 12 0v5l2 2H4z'/><path d='M10 21h4'/>"),
    "deaktivieren": ("Kreis mit Schrägstrich",
            "<circle cx='12' cy='12' r='9'/><path d='M5.6 5.6l12.8 12.8'/>"),
    "dashboard": ("Kacheln (Dashboard anpassen, Übersicht)",
            "<rect x='3' y='3' width='7' height='9' rx='1'/><rect x='14' y='3' width='7' height='5' rx='1'/>"
            "<rect x='14' y='12' width='7' height='9' rx='1'/>"
            "<rect x='3' y='16' width='7' height='5' rx='1'/>"),
    "werkzeugleiste": ("Leiste mit Knöpfen (Werkzeugleiste konfigurieren)",
            "<rect x='3' y='4' width='18' height='6' rx='1.5'/><path d='M7 7h.01M11 7h.01M15 7h.01'/>"
            "<path d='M6 14h12M6 18h8'/>"),
    "panel_rechts": ("Fenster mit rechter Leiste (Info-Panel)",
            "<rect x='3' y='4' width='18' height='16' rx='2'/><path d='M15 4v16'/>"),
    "layout": ("Fensteraufteilung (Arbeitsbereich speichern)",
            "<rect x='3' y='4' width='18' height='16' rx='2'/><path d='M3 10h18M10 10v10'/>"),
    "thema": ("Mond (Hell/Dunkel)",
            "<path d='M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z'/>"),
    "tastenkuerzel": ("Tastatur",
            "<rect x='2' y='6' width='20' height='12' rx='2'/>"
            "<path d='M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10'/>"),
    "datenbank": ("Datenbank-Zylinder (PostgreSQL, Cache)",
            "<ellipse cx='12' cy='5' rx='8' ry='3'/><path d='M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5'/>"
            "<path d='M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3'/>"),
    "datensicherung": ("Datenbank mit Plus (Datensicherung erstellen)",
            "<ellipse cx='10' cy='5' rx='7' ry='2.5'/><path d='M3 5v13c0 1.4 3.1 2.5 7 2.5M17 5v6'/>"
            "<path d='M3 11.5c0 1.4 3.1 2.5 7 2.5'/><path d='M18 14v6M15 17h6'/>"),
    "server": ("Server-Einschübe",
            "<rect x='4' y='3' width='16' height='7' rx='1.5'/>"
            "<rect x='4' y='14' width='16' height='7' rx='1.5'/><path d='M8 6.5h.01M8 17.5h.01'/>"),
    "benutzer": ("Person (Benutzer anmelden/wechseln)",
            "<circle cx='12' cy='8' r='4'/><path d='M4 21c1-4 4-6 8-6s7 2 8 6'/>"),
    "kollegen": ("Zwei gleichrangige Personen (Kollegen, gemeinsamer Ordner)",
            "<circle cx='7.5' cy='8' r='3'/><circle cx='16.5' cy='8' r='3'/>"
            "<path d='M2 20c.6-3 2.5-5 5.5-5s4.9 2 5.5 5M11 20c.6-3 2.5-5 5.5-5s4.9 2 5.5 5'/>"),
    "ansprechpartner": ("Visitenkarte",
            "<rect x='3' y='5' width='18' height='14' rx='2'/><circle cx='9' cy='11' r='2'/>"
            "<path d='M6 16c.5-1.5 1.6-2.2 3-2.2s2.5.7 3 2.2M15 10h3M15 14h3'/>"),
    "kunde_neu": ("Person mit Plus",
            "<circle cx='10' cy='8' r='4'/><path d='M3 21c.8-3.8 3.5-6 7-6 1.5 0 2.8.4 3.9 1.1'/>"
            "<path d='M18 14v6M15 17h6'/>"),
    "rechte": ("Schild mit Person (Rechte, Admin-Schutz)",
            "<path d='M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z'/><circle cx='12' cy='10' r='2.5'/>"
            "<path d='M8 17c.8-2 2.2-3 4-3s3.2 1 4 3'/>"),
    "sperren": ("Schloss (Abmelden und sperren, Passwort)",
            "<rect x='5' y='11' width='14' height='10' rx='2'/><path d='M8 11V7a4 4 0 0 1 8 0v4'/>"),
    "abmelden": ("Tür mit Pfeil nach außen",
            "<path d='M9 4H5v16h4M15 8l4 4-4 4M19 12H9'/>"),
    "beenden": ("Ein/Aus",
            "<path d='M12 3v8'/><path d='M6.3 6.3a8 8 0 1 0 11.4 0'/>"),
    "lizenz": ("Schlüssel",
            "<circle cx='8' cy='15' r='4'/><path d='M11 12l9-9M17 6l3 3M14.5 8.5l2 2'/>"),
    "update": ("Pfeil in Ablage (Update installieren)",
            "<path d='M12 3v12M7 10l5 5 5-5'/><path d='M4 17v3h16v-3'/>"),
    "ki": ("Funke (KI)",
            "<path d='M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z'/>"
            "<path d='M19 16v4M17 18h4'/>"),
    "ki_assistent": ("Sprechblase mit Funke (KI-Assistent)",
            "<path d='M4 5h16v11H9l-5 4z'/>"
            "<path d='M12 7.5l.9 2.1 2.1.9-2.1.9-.9 2.1-.9-2.1-2.1-.9 2.1-.9z'/>"),
    "lernen": ("Doktorhut (Lernzentrale)",
            "<path d='M2 9l10-5 10 5-10 5z'/><path d='M6 11v5c3 2 9 2 12 0v-5M22 9v5'/>"),
    "assistent": ("Zauberstab (Assistent, Vorschläge)",
            "<path d='M4 20L15 9'/><path d='M13 7l4 4'/><path d='M18 3v3M16.5 4.5h3M20 9v2M19 10h2'/>"),
    "hilfe": ("Fragezeichen im Kreis",
            "<circle cx='12' cy='12' r='9'/>"
            "<path d='M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 1-1 1.7M12 17h.01'/>"),
    "anleitung": ("Aufgeschlagenes Buch (Anleitung)",
            "<path d='M4 4h6a2 2 0 0 1 2 2v14a2 2 0 0 0-2-2H4zM20 4h-6a2 2 0 0 0-2 2v14a2 2 0 0 1 2-2h6z'/>"),
    "info": ("i im Kreis (Über)",
            "<circle cx='12' cy='12' r='9'/><path d='M12 11v6M12 7.5h.01'/>"),
    "neuigkeiten": ("Megafon (Was ist neu)",
            "<path d='M3 10v4h3l8 5V5L6 10z'/><path d='M18 9a4 4 0 0 1 0 6'/>"),
    "support": ("Rettungsring (Support-Paket)",
            "<circle cx='12' cy='12' r='9'/><circle cx='12' cy='12' r='4'/>"
            "<path d='M5.6 5.6l3.6 3.6M14.8 14.8l3.6 3.6M18.4 5.6l-3.6 3.6M9.2 14.8l-3.6 3.6'/>"),
    "systempruefung": ("Puls-Linie (Systemprüfung, Diagnose)",
            "<path d='M3 12h4l2-5 4 10 2-5h6'/>"),
    "code": ("Spitze Klammern (Entwickler)",
            "<path d='M8 7l-5 5 5 5M16 7l5 5-5 5M14 4l-4 16'/>"),
    "schalter": ("Kippschalter (Funktionen ein/aus)",
            "<rect x='2' y='7' width='20' height='10' rx='5'/><circle cx='16' cy='12' r='3'/>"),
    "scannen": ("Strichcode im Rahmen",
            "<path d='M3 7V4h4M17 4h4v3M21 17v3h-4M7 20H3v-3'/><path d='M7 8v8M10 8v8M14 8v8M17 8v8'/>"),
    "beginnen": ("Start im Kreis (Arbeitsgang beginnen/fortsetzen, Abspielen)",
            "<circle cx='12' cy='12' r='9'/><path d='M10 8.5v7l5.5-3.5z'/>"),
    "unterbrechen": ("Pause im Kreis",
            "<circle cx='12' cy='12' r='9'/><path d='M10 9v6M14 9v6'/>"),
    "abschliessen": ("Haken im Kreis (Abschließen, Fertigmeldung)",
            "<circle cx='12' cy='12' r='9'/><path d='M8 12l3 3 5-6'/>"),
    "problem": ("Warndreieck (Problem melden, Konflikte)",
            "<path d='M12 3L2 20h20z'/><path d='M12 10v4M12 17h.01'/>"),
    "ausschuss": ("Kreuz im Kreis (Ausschuss/Nacharbeit)",
            "<circle cx='12' cy='12' r='9'/><path d='M9 9l6 6M15 9l-6 6'/>"),
    "teilmenge": ("Viertelkreis (Teilmenge)",
            "<circle cx='12' cy='12' r='9'/><path d='M12 3v9h9'/>"),
    "status": ("Fahne (Status setzen)",
            "<path d='M5 21V4h12l-2 4 2 4H5'/>"),
    "referenz": ("Pinnnadel (als Referenz festhalten)",
            "<path d='M9 3h6l-1 6 4 3H6l4-3z'/><path d='M12 12v9'/>"),
    "bibliothek": ("Bücher im Regal (Bauteilbibliothek)",
            "<path d='M4 4h4v16H4zM10 4h4v16h-4z'/><path d='M16 5.5l3.5-1 3 14.5-3.5 1z'/>"),
    "step_viewer": ("3D-Körper mit Auge",
            "<path d='M10 2.5l6.5 3.7v3.3M3.5 6.2v7.6L10 17.5'/>"
            "<path d='M10 10l6.5-3.8M10 10L3.5 6.2M10 10v4M10 2.5L3.5 6.2'/>"
            "<path d='M12 18s2-3.5 5-3.5 5 3.5 5 3.5-2 3.5-5 3.5-5-3.5-5-3.5z'/>"
            "<circle cx='17' cy='18' r='1'/>"),
    "step_import": ("3D-Körper mit Pfeil hinein",
            "<path d='M10 2.5l6.5 3.7v3.3M3.5 6.2v7.6L10 17.5'/>"
            "<path d='M10 10l6.5-3.8M10 10L3.5 6.2M10 10v4M10 2.5L3.5 6.2'/>"
            "<path d='M22 18h-8M17 15l-3 3 3 3'/>"),
    "step_export": ("3D-Körper mit Pfeil hinaus (STEP/STL speichern)",
            "<path d='M10 2.5l6.5 3.7v3.3M3.5 6.2v7.6L10 17.5'/>"
            "<path d='M10 10l6.5-3.8M10 10L3.5 6.2M10 10v4M10 2.5L3.5 6.2'/>"
            "<path d='M14 18h8M19 15l3 3-3 3'/>"),
    "dxf_import": ("2D-Kontur mit Pfeil hinein",
            "<path d='M3 15l3-9 8 2 1 7z'/><path d='M22 18h-8M17 15l-3 3 3 3'/>"),
    "skalieren": ("Ecke mit Diagonalpfeil",
            "<path d='M4 20h6v-6H4zM14 4h6v6'/><path d='M10 14L20 4'/>"),
    "schritt_zurueck": ("Winkel nach links (Schritt zurück)",
            "<path d='M15 6l-6 6 6 6'/>"),
    "sortieren": ("Gegenläufige Pfeile auf/ab (Reihenfolge umkehren)",
            "<path d='M7 4v16M3 16l4 4 4-4M17 20V4M13 8l4-4 4 4'/>"),
    "schritt_vor": ("Winkel nach rechts (nächster Schritt)",
            "<path d='M9 6l6 6-6 6'/>"),
}

# Normalisierter Menü-/Knopftext → Symbol-ID (siehe schluessel)
MENUE_SYMBOL = {
    # Menü nach Aufgaben und Gruppen im Menü „Ausgaben“ (UI-Masterplan P3/P4)
    "Zusammenarbeit": "kollegen", "Daten und Sicherung": "datensicherung", "Analyse": "kostentreiber",
    "Versenden und Abschluss": "angebot_versenden", "Dokumente und Export": "angebot_pdf",
    "Material und Einkauf": "materialanfrage", "Prüfen und Vergleichen": "vergleich",
    "Positionen und Fertigung": "position_bearbeiten",
    "Alle Ausgaben im Überblick": "ausgaben",           # UI 3.0 U4: Ausgabe-Bereich
    "Neues Angebot": "angebot_neu", "Neues Angebot aus STEP": "angebot_aus_step", "Aus STEP": "angebot_aus_step",
    "STEP-Viewer (Datei ansehen und prüfen)": "step_viewer", "STEP-Viewer": "step_viewer",
    "Neue Fassung des Angebots": "fassung", "Neue Fassung": "fassung", "Benutzer und gemeinsamer Ordner": "kollegen",
    "Benutzer anmelden": "benutzer", "Benutzer wechseln": "benutzer", "Abmelden und sperren": "sperren",
    "Abmelden und beenden": "abmelden", "Beenden": "beenden", "Ablageordner öffnen (PDF, CSV)": "ordner",
    "Datenordner öffnen": "ordner", "Lizenzordner öffnen": "ordner", "Protokollordner öffnen": "ordner",
    "Ordner öffnen": "ordner", "Ordner der Akte öffnen": "ordner", "Angebotsordner öffnen": "ordner",
    "Datensicherung erstellen": "datensicherung", "Sicherung wiederherstellen": "wiederherstellen",
    "Alte Angebote archivieren": "archiv", "Angebote archivieren": "archiv", "Archiv durchsuchen": "archiv",
    "Abgleich-Konflikte": "problem", "Mit den Kollegen abgleichen": "abgleich", "Abgleichen": "abgleich",
    "Kollegen im gemeinsamen Ordner": "kollegen", "Gemeinsamen Ordner prüfen": "pruefen",
    "Gemeinsamen Ordner umziehen": "ordner", "Arbeitsplatz einrichten (Assistent)": "assistent",
    "Daten exportieren": "export", "Daten importieren": "import", "Datenbank (PostgreSQL)": "datenbank",
    "Serververwaltung": "server", "Schnellpreis": "schnellpreis", "Neue Kalkulation (Schnellpreis)": "schnellpreis",
    "Dokumentenablage / ERP-Verknüpfung": "ablage", "Dokumentenablage öffnen": "ablage",
    "Angebote vergleichen": "vergleich", "Angebotsvergleich": "vergleich", "Angebots-Auswertung": "auswertung",
    "Automatik-Protokoll": "protokoll", "Kostentreiber": "kostentreiber", "Maschinenauslastung": "auslastung",
    "Monatsbericht": "auswertung", "Offene Angebote prüfen": "pruefen", "Online-Preise": "preis_aktualisieren",
    "Preis-Simulator": "regler", "Prüfangebote": "pruefen", "Prüfregeln (Regelkatalog)": "checkliste",
    "Reklamationen": "reklamation", "KI-Assistent": "ki_assistent", "KI-Zentrale": "ki", "Lernzentrale": "lernen",
    "Produktionsdaten-Intelligenz": "ki", "Rückgängig": "rueckgaengig", "Wiederholen": "wiederholen",
    "Ausschneiden": "ausschneiden", "Kopieren": "kopieren", "Einfügen": "einfuegen", "Neu": "neu",
    "Löschen": "loeschen", "Suchen": "suche", "Eingabe speichern": "sichern", "Speichern": "sichern",
    "Aktualisieren": "aktualisieren", "Optimieren": "optimieren", "STEP importieren": "step_import",
    "Angebot (PDF)": "angebot_pdf", "Werkstattpapiere (PDF)": "werkstatt_pdf", "Kalkulation (PDF)": "kalkulation_pdf",
    "Staffelpreise rechnen": "staffel", "Angebot schließen": "schliessen",
    "Nächster offener Punkt": "naechster_punkt", "Vorheriger offener Punkt": "naechster_punkt",
    "Position duplizieren": "position_duplizieren", "Position nach oben": "nach_oben",
    "Position nach unten": "nach_unten", "Stückzahl ändern": "stueckzahl",
    "Materialanfrage (E-Mail)": "materialanfrage", "Kundenübersicht": "kunden", "Neuen Kunden anlegen": "kunde_neu",
    "Neuer Kunde": "kunde_neu", "Kunden bearbeiten": "bearbeiten", "Ansprechpartner": "ansprechpartner",
    "Kundenhistorie": "protokoll", "Angebote des Kunden": "angebote", "Aufträge des Kunden": "auftraege",
    "Dokumente und Anhänge": "ordner", "Archivierte Kunden": "archiv", "Tabellenansicht (alle Felder)": "tabelle",
    "CSV-Datei": "import", "Excel-Datei (.xlsx)": "import", "Import": "import", "Export": "export", "Export / Import": "export", "Kalkulation aktualisieren": "aktualisieren",
    "Kalkulation starten (Optimieren)": "optimieren",
    "Suchen und ausführen": "suche", "Info-Panel rechts": "panel_rechts",
    "Aktuellen Arbeitsbereich speichern": "layout", "Standardlayout wiederherstellen": "wiederherstellen",
    "Fenstergrößen zurücksetzen": "wiederherstellen", "Werkzeugleiste konfigurieren": "werkzeugleiste",
    "Meine Werkzeugleiste konfigurieren": "werkzeugleiste", "Dashboard anpassen": "dashboard",
    "Hell / Dunkel umschalten": "thema", "Bedienungsanleitung (PDF)": "anleitung", "Bedienungsanleitung": "anleitung",
    "Kurzanleitung (PDF)": "anleitung", "Erste Schritte": "hilfe", "Tastenkürzel": "tastenkuerzel",
    "Lizenz": "lizenz", "Lizenzbedingungen": "lizenz", "Referenzangebote prüfen": "pruefen",
    "Support-Paket erstellen": "support", "Systemprüfung": "systempruefung",
    "Update aus .rlupdate installieren": "update", "Update-Center": "update", "Was ist neu": "neuigkeiten",
    "Über": "info", "Admin-Schutz der Einstellungen": "rechte", "Arbeitsplätze und Rechte": "rechte",
    "Arbeitsplätze, Benutzer und Rechte": "rechte", "Angebots-Cache": "datenbank",
    "Speicher und Sicherungen": "datensicherung",
    "Diagnose: Rechenzähler": "systempruefung", "Einstellungen auf Vorgabe zurücksetzen": "wiederherstellen",
    "Einstellungen sichern": "sichern", "Einstellungen wiederherstellen": "wiederherstellen",
    "Funktionen ein/aus": "schalter", "Hauptadmin-Datei für weitere Rechner speichern": "export",
    "Passwort ändern": "sperren", "Entwickler-Übersicht": "code", "Einstellungen exportieren": "export",
    "Einstellungen importieren": "import", "Mein Profil exportieren": "export", "Mein Profil importieren": "import",
    "Einstellungen öffnen": "einstellungen", "Als Admin freischalten": "sperren", "Änderungsverlauf": "protokoll",
    "Seite auf Standard": "wiederherstellen", "Bild wählen": "bild", "Deaktivieren": "deaktivieren",
    "Duplizieren": "duplizieren", "Entfernen": "loeschen", "Bearbeiten": "bearbeiten", "Anpassen": "einstellungen",
    "Neue Position": "position_neu", "Bauteil hinzufügen": "position_neu", "Position ergänzen": "position_neu",
    "3D-Ansicht": "ansicht3d", "3D-Vorschau": "ansicht3d", "Satz in 3D": "ansicht3d", "Ausgaben": "ausgaben",
    "Drucken": "ausgaben", "Auftragsbestätigung (PDF)": "auftragsbestaetigung",
    "Etiketten mit QR-Code (PDF)": "etikett", "Etiketten": "etikett", "Prüfplan / Messprotokoll (PDF)": "pruefplan",
    "Angebotsdokument erstellen": "angebotsakte", "Komplettes Dokument öffnen": "angebotsakte",
    "Lieferschein": "lieferschein", "Palettenbegleitschein": "palette", "Palettenschein": "palette",
    "Palettenscheine drucken": "palette", "Verladebereit": "palette", "Versendet": "versand",
    "Angebot per E-Mail": "angebot_versenden", "E-Mail der Stufe": "angebot_versenden",
    "Fertigstellen (PDF, E-Mail, Verschickt)": "abschliessen", "Fertigstellen": "abschliessen",
    "Weiter: Angebot (PDF)": "angebot_pdf", "PDF der Stufe": "angebot_pdf", "Angebot (PDF) erstellen": "angebot_pdf",
    "Kundenangebot öffnen": "angebot_pdf", "Interne Kalkulation öffnen": "kalkulation_pdf",
    "Technisches Kalkulationsblatt öffnen": "kalkulation_pdf", "Gesamtkalkulation (PDF)": "kalkulation_pdf",
    "Kopf + Positionen": "export", "Nur Angebotskopf": "export", "Nur Angebotspositionen": "export",
    "Angebot exportieren (CSV)": "export", "Teilebilder je Position (PNG)": "bild",
    "Übergabe an CAM (Ordner)": "maschine", "Stückliste je Satz/Baugruppe": "stueckliste",
    "Stückliste (CSV)": "stueckliste", "Werkstattpapiere mit Schnittplan (PDF)": "werkstatt_pdf",
    "Zeichnung / Abwicklung (PDF)": "abwicklung", "Abwicklung 1:1 drucken (PDF)": "abwicklung",
    "Letztes PDF öffnen": "pdf", "Angebots-Check": "pruefen", "Kalkulation prüfen (Angebots-Check)": "pruefen",
    "Angebotsvarianten A–E": "alternative", "Varianten vergleichen": "vergleich",
    "Mit voriger Fassung vergleichen": "vergleich", "Warum teurer? Positionen vergleichen": "kostentreiber",
    "Als Referenzangebot festhalten": "referenz", "Arbeitsgänge vorschlagen": "assistent",
    "Füllteile vorschlagen": "schnittplan", "Bauteilbibliothek": "bibliothek", "Dateien im Austausch": "austausch",
    "Fertigungsstatus": "produktion", "Freigeben (Admin)": "freigeben", "Lieferantenangebote": "zukauf",
    "Verlauf der Lieferanten-Anfragen": "protokoll", "Material aus Lager": "lager", "Material": "material",
    "Material und Materialkosten": "material", "Nachfassen vermerken": "nachfassen", "Wiedervorlage": "wiedervorlage",
    "Rückfrage an Kunden": "rueckfrage", "Reklamation erfassen": "reklamation",
    "Position als Vorlage speichern": "vorlage", "Als Vorlage speichern": "vorlage", "Preisleiter": "preiskurve",
    "Schneidweg berechnen": "schneidweg", "Schweißnaht": "schweissnaht", "Teilefamilie aus Position": "teilefamilie",
    "Übersicht": "dashboard", "Zusatzarbeiten": "zusatz", "Maschinenzeiten und -vergleich": "maschine",
    "Zukaufteile": "zukauf", "3D aus STEP nachladen": "step_import",
    "Alle Schweißbaugruppen nachrechnen": "kalkulation", "Als Satz zusammenfassen": "satz",
    "Alternative erstellen": "alternative", "Alternativen anzeigen und vergleichen": "vergleich",
    "An den Anfang": "nach_oben", "Ans Ende": "nach_unten", "Nach oben": "nach_oben", "Nach unten": "nach_unten",
    "Anbauteile prüfen": "pruefen", "Art ändern (Blech / Rohr / Dreh-/Frästeil)": "art_aendern",
    "Ausführungen durchspielen (was wäre wenn)": "regler", "Baugruppe bearbeiten": "schweissbaugruppe",
    "Baugruppe in anderes Angebot kopieren": "kopieren", "Blech-Editor": "blech", "Bohrungen prüfen": "pruefen",
    "Für markierte setzen": "bearbeiten", "Geometrie geprüft / nur kalkuliert": "pruefen",
    "Im STEP-Viewer öffnen": "step_viewer", "Position im STEP-Viewer": "step_viewer",
    "Material suchen und zuweisen": "material", "Muster an/aus": "muster", "Neue Zusatzarbeit": "zusatz",
    "Zusatzarbeit für ganzen Satz": "zusatz", "Positionen aus anderem Angebot übernehmen": "import",
    "Positionen löschen": "loeschen", "Bauteil löschen": "loeschen",
    "Positionsnummern neu vergeben (10, 20, 30 …)": "stueckzahl", "Richtpreis Dreh-/Frästeil": "drehteil",
    "Rohr teilen": "rohr_teilen", "STEP-Merkmale prüfen": "pruefen", "Geometrie prüfen (STEP-Merkmale)": "pruefen",
    "Satz auflösen (Einzelteile)": "satz", "Satz bearbeiten (Anzahl Sätze)": "satz",
    "Satz per Text ändern": "bearbeiten", "Satz → Schweißbaugruppe": "schweissbaugruppe",
    "Schweißbaugruppe → Satz": "satz", "Stege abtrennen an/aus": "schnitt",
    "Teil wenden (gewendetes Duplikat)": "spiegeln", "Wenden erlaubt / nicht wenden": "spiegeln",
    "Teilefamilie (mehrere Längen/Varianten)": "teilefamilie", "Virtuelles Bauteil als STEP": "step_export",
    "Wandstärke ändern": "materialstamm", "Zukaufteile bearbeiten": "zukauf",
    "Ähnliche Teile und Revisionen": "suche", "Bauteil bearbeiten (Editor)": "position_bearbeiten",
    "Bauteil kopieren": "position_duplizieren", "3D-Editor öffnen": "position_bearbeiten",
    "STEP-Viewer (3D-Ansicht)": "ansicht3d", "STEP-Datei öffnen": "step_import",
    "Bauteile importieren (STEP, DXF)": "step_import", "Bolzenschweißen": "schweissnaht", "Schweißen": "schweissnaht",
    "Einnietmuttern setzen": "normteil", "Einpressmuttern setzen": "normteil",
    "Endkappen/Stopfen einsetzen": "normteil", "Montage Verbindungselemente": "normteil", "Gravur extra": "gravur",
    "Fräsen nach Bearbeitung": "fraesen", "Trennmittel innen": "oberflaeche",
    "Als Einzelangebot erstellen": "angebot_neu", "Einzelangebot öffnen": "oeffnen", "Einzelangebot": "angebote",
    "Neue Fassung aus Stufe": "fassung", "Neue Stufe": "staffel_neu", "Schnittschema": "schnittplan",
    "Sinnvolle Stufen": "assistent", "Standard-Staffeln": "staffel", "Stufe bearbeiten": "bearbeiten",
    "Stufe beauftragen": "auftraege", "Stufen löschen": "loeschen", "Aus Rückmeldungen übernehmen": "import",
    "Auswertung aller Aufträge": "auswertung", "Ist-Werte löschen": "loeschen", "Ist-Zeiten aus CSV": "import",
    "Nachkalkulation (PDF)": "nachkalkulation", "Zur Position": "naechster_punkt", "Öffnen": "oeffnen",
    "Als verschickt markieren": "status", "Angebot öffnen": "oeffnen", "An Kollegen übergeben": "uebergeben", "Übernahme anfragen": "uebergeben",
    "In Auftrag übernehmen": "auftraege", "In Auftrag umwandeln (beauftragt)": "auftraege",
    "Auftrag übergeben": "auftraege", "Rahmenauftrag aus Angebot": "rahmenauftrag", "Notiz an Kollegen": "notiz",
    "Verlauf (wer hat was geändert)": "protokoll", "Absage mit Grund": "deaktivieren",
    "ERP-Nummer eingeben": "bearbeiten", "Erstellen / neu erzeugen": "angebotsakte", "Vergleichen": "vergleich",
    "Vergleichen … (zwei Angebote markieren)": "vergleich", "Angebot kopieren": "kopieren",
    "Letzte Angebote": "protokoll", "Alle Angebote": "angebote", "Abwesenheit": "kalender", "Outlook": "mail",
    "Auswertung": "auswertung", "Filter": "filter", "Tabelle": "tabelle", "Hochladen": "hochladen",
    "Neuer Ordner": "ordner", "Senden": "angebot_versenden", "Benachrichtigungen": "glocke",
    "Fassung wiederherstellen": "wiederherstellen", "In Kalkulation": "kalkulation", "Suche merken": "favorit",
    "Vorschau": "blick", "Abschließen": "abschliessen", "Erneut senden (Erinnerung)": "angebot_versenden",
    "Gesendete in Outlook prüfen": "pruefen", "Ist gesendet": "abschliessen", "Kalkulation öffnen": "kalkulation",
    "Materialliste / Materialanfrage": "materialanfrage", "Angebot lösen": "loesen", "Angebot übernehmen": "import",
    "Status": "status", "Status setzen": "status", "Archivieren": "archiv", "Lieferdatum": "kalender",
    "Verladeliste": "checkliste", "Für den Kunden": "ordner", "Weitere Aktionen": "mehr", "Beginnen": "beginnen",
    "Fortsetzen": "beginnen", "Unterbrechen": "unterbrechen", "Problem melden": "problem",
    "Problem gelöst": "abschliessen", "Teilmenge": "teilmenge", "Ausschuss / Nacharbeit": "ausschuss",
    "Rückmeldung stornieren": "rueckgaengig", "Fertigmeldung": "abschliessen", "Auslastung": "auslastung",
    "Export (JSON/CSV)": "export", "Fertigungslos": "satz", "Materialbedarf": "material", "Restplan": "reststueck",
    "Scannen": "scannen", "Stangen melden": "schnittplan", "Teil suchen": "suche", "Aus Angebot": "import",
    "Neuer Rahmenauftrag": "rahmenauftrag", "Produktionsstatus": "produktion", "Prüfplan": "pruefplan",
    "Neue Abmessung": "materialstamm", "Neues Material": "materialstamm",
    "Neuer Werkstoff (Einstellungen)": "werkstoff", "Neuer Lieferantenpreis": "preis",
    "Abmessung archivieren": "archiv", "Werkstoff archivieren": "archiv", "Abmessung duplizieren": "duplizieren",
    "Werkstoff duplizieren": "duplizieren", "Als CSV exportieren (markierte)": "export",
    "Liste als CSV exportieren": "export", "Als Favorit markieren": "favorit",
    "Den markierten Positionen des offenen Angebots zuweisen": "material",
    "Im Materialstamm inaktiv setzen": "deaktivieren", "In Tabelle Preise zeigen": "tabelle",
    "Lieferantenvergleich": "vergleich", "Mehrere ändern": "bearbeiten", "ERP-Einkauf (EK-CSV) einlesen": "import",
    "Preisliste eines Lieferanten importieren (CSV/Excel)": "import",
    "Profile und Werkstoffe aus dem EK anlegen": "import", "Dubletten suchen und zusammenführen": "duplizieren",
    "Alle Kombinationen Abmessung × Werkstoff zeigen": "tabelle", "Archivierte zeigen": "archiv",
    "Tabelle Lieferlängen öffnen": "tabelle", "Tabelle Material-Lieferanten öffnen": "tabelle",
    "Tabelle Preise öffnen": "tabelle", "Tabelle Profile öffnen": "tabelle", "Tabelle Werkstoffe öffnen": "tabelle",
    "Prüfvorschläge": "pruefen", "Materialpreise aktualisieren": "preis_aktualisieren", "Material suchen": "suche",
    "Materialverwaltung": "materialstamm", "Werkstoffe": "werkstoff", "Lager": "lager", "Neue Zeile": "neu",
    "Zeilen löschen": "loeschen", "Ladungsträger": "palette", "Ladungsträger entfernen": "loeschen",
    "Aus Angebot laden": "import", "Frachtdaten pflegen": "bearbeiten", "In Historie speichern": "sichern",
    "Packvorschlag": "nesting", "Erweiterte Einstellungen": "einstellungen", "Mehr": "mehr", "Weitere": "mehr",
    "Dashboard (Start)": "start", "Angebotsliste": "angebote", "Anfragen": "anfragen", "Kunden": "kunden",
    "Aufträge": "auftraege", "Produktion": "produktion", "Auswertungen": "auswertung", "Zukaufartikel": "zukauf",
    "Einstellungen": "einstellungen", "Favoriten": "favorit", "Zuletzt verwendet": "vorher",
}

# Bewusst ohne Symbol (dokumentierte Ausnahmen): Ansicht-/Spalten-Umschalter, Filter-Chips, Statusfilter
AUSNAHMEN = frozenset({
    "Abgeschlossen",
    "Abgelehnt", "Alle", "Alle aufklappen", "Angebot", "Angebot erhalten",
    "Angebotskopf, Kalkulation und Fracht links ein-/ausklappen", "Automatisch (ab 1600 px mit Text)",
    "Automatisch (drei Spalten ab Full HD, 1920 px)", "Automatisch: Spalten mit Werten zeigen", "Avisierung",
    "Beauftragt", "Berechnete Werte (Programm)", "Detailbereich unter den Positionen",
    "Drei Spalten: Kopf, Kalkulation und Fracht links", "Einfacher Modus", "Entwurf", "Erfassen", "Erweitert",
    "Experte", "Fenster mit Inhalt maximiert öffnen", "Fertig (7 Tage)", "Fällig", "Grund", "Hebebühne", "Häufig",
    "In Bearbeitung", "Kacheln", "Kalkulation", "Karten", "Klassische Menüleiste (alle Menüs nebeneinander)",
    "Kompakt", "Meine Aufgaben", "Meine Werkzeugleiste", "Mit Beschriftung", "Neue Dateien",
    "Nur Fehler und Warnungen", "Nur Symbole", "Nächster Reiter", "Nächster Unterreiter", "Offene Rückfragen",
    "Preis", "Prüfen", "Rest wie geplant", "STEP-Werte (aus CAD)", "Sicherheit", "Spalten", "Spalten wie ab Werk",
    "Später", "Standard", "Tablet", "Verschickt", "Vorgang", "Vorheriger Reiter", "Vorheriger Unterreiter",
    "Wartezeit", "Weitere Spalten", "Zuletzt", "Zuordnung bestätigen", "Zusatzarbeiten unter Position",
    "Zwei Spalten: Kopf über den Positionen", "fällig am",
})

# Knöpfe, deren Text nur ein Zeichen ist: Symbol statt Zeichen (Tooltip nennt die Funktion). ★/☆ und » bleiben:
# sie wechseln ihren Text als Zustand (Favorit an/aus, Leiste auf/zu)
ZEICHEN_KNOPF = {"⋯": "mehr", "↑": "sortieren"}


def schluessel(text):
    """Text eines Menüpunkts/Knopfs ohne &, Tastenkürzel, führende Zeichen (▶ ✓ ⚠ ★ …), Zähler, „…“ und „▾“."""
    t = (text or "").split("\t")[0].replace("&&", "\0").replace("&", "").replace("\0", "&").strip()
    t = re.sub(r"^\d+\n", "", t)
    t = re.sub(r"^[▶⏸⏵✓⚠★☆↺↑+\s]+", "", t)
    t = re.sub(r"\s*(▾|▸|»)$", "", t)
    t = re.sub(r"\s*\(leer\)$", "", t)
    t = re.sub(r"\s+\d+$", "", t)
    t = re.sub(r"\s*\(\d+\)", "", t)
    t = re.sub(r"\s*…\s*", " ", t).strip()
    return t


MENUE_SYMBOL = {schluessel(k): v for k, v in MENUE_SYMBOL.items()}
AUSNAHMEN = frozenset(schluessel(k) for k in AUSNAHMEN)
