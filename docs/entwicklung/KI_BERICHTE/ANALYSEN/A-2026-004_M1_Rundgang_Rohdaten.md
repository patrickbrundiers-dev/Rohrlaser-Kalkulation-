# Modul-Rundgang (A-2026-004 Ergänzung A, Paket M1)

Alles an: 786 sichtbare Einstiege. Je Schalter: was verschwindet, was mit Modul-Schlagwort sichtbar bleibt (Verdacht, von Hand prüfen).

| Schalter | verschwindet | Verdacht sichtbar | davon grau |
|---|---|---|---|
| `funktion_blech` | 1 | 11 | 0 |
| `funktion_zukauf` | 5 | 7 | 1 |
| `funktion_zukauf_stamm` | 0 | 1 | 0 |
| `funktion_fracht` | 2 | 8 | 0 |
| `funktion_schweissen` | 1 | 9 | 0 |
| `funktion_knick_steck` | 1 | 10 | 0 |
| `funktion_materialanfrage` | 4 | 6 | 0 |
| `funktion_angebot_mail` | 2 | 4 | 0 |
| `funktion_nachfassen` | 2 | 3 | 0 |
| `funktion_wiedervorlage` | 2 | 4 | 0 |
| `funktion_nachkalkulation` | 0 | 2 | 0 |
| `funktion_auslastung` | 2 | 13 | 0 |
| `funktion_reklamation` | 1 | 2 | 0 |
| `funktion_etiketten` | 1 | 2 | 0 |
| `funktion_ab` | 0 | 5 | 0 |
| `funktion_schnellpreis` | 1 | 4 | 0 |
| `funktion_simulator` | 1 | 1 | 0 |
| `funktion_vergleich` | 1 | 4 | 0 |
| `funktion_onlinepreise` | 1 | 3 | 0 |
| `funktion_teuerung` | 0 | 1 | 0 |
| `funktion_muster` | 0 | 6 | 0 |
| `funktion_abruf` | 0 | 15 | 0 |
| `funktion_erp_preise` | 1 | 6 | 0 |
| `funktion_maschinenvergleich` | 0 | 1 | 0 |
| `funktion_schnellimport` | 1 | 1 | 0 |
| `funktion_co2` | 0 | 3 | 0 |
| `funktion_lernen` | 1 | 3 | 0 |
| `funktion_regelvorschlaege` | 0 | 1 | 0 |
| `funktion_preis_hinweise` | 0 | 1 | 0 |
| `funktion_chance` | 0 | 1 | 0 |
| `auftraege_aktiv` | 6 | 35 | 3 |
| `versand_aktiv` | 2 | 7 | 0 |
| `fertigung_aktiv` | 2 | 5 | 0 |
| `lager_aktiv` | 2 | 9 | 1 |
| `reste_aktiv` | 0 | 4 | 0 |
| `anfragen_verwaltung` | 3 | 12 | 1 |
| `rahmen_aktiv` | 2 | 8 | 0 |
| `austausch_aktiv` | 2 | 2 | 0 |

## `funktion_blech`

Schlagworte: Blech

Verschwindet (1): Einstellung: Blech-Richtpreis

Verdacht, noch sichtbar:
- Palette: Einstellung: 3D-Ansicht: Material (färbt Außen-/Innenwand und Blech; Konturfarben bleiben)
- Palette: Einstellung: Aufschlag Bleche im Angebot
- Palette: Einstellung: Bleche und Kantteile
- Palette: Einstellung: Breite je Mikrosteg nach Wand-/Blechdicke (ab Dicke mm: Breite mm; …)
- Palette: Einstellung: Experte: gekantetes Blech statt Profil, wenn Volumen unter Anteil von Querschnitt × Länge
- Palette: Einstellung: Gravur: Artikelnummer auf Bleche und Rohre einer Schweißbaugruppe gravieren (Vorgabe des Häkchens im Baugruppen-Editor)
- Palette: Einstellung: Interner Einkauf: E-Mail-Adresse Blech (leer = alles an die Adresse oben)
- Palette: Einstellung: Kantbarkeit: V-Öffnung = Faktor × Blechdicke
- Palette: Einstellung: Rüsten und Programmieren Blechlaser je Auftrag [€]
- Palette: Einstellung: STEP-Import: Flachstahl bis Breite [mm] (breitere flache Teile sind Bleche)
- Palette: Einstellung: Stundensatz Blechlaser [€/h]

## `funktion_zukauf`

Schlagworte: Zukauf

Verschwindet (5): Aktion: Zukaufteile …; Einstellung: Dreh-/Frästeil-Richtpreis; Einstellung: Dreh-/Frästeil-Zeiten und Machbarkeit; Palette: Reiter: Zukaufartikel; Reiter: Zukaufartikel

Verdacht, noch sichtbar:
- Aktion: Zukaufartikel (grau: Diese Seite ist ausgeschaltet oder für diesen Benutzer nicht freigegeben)
- Palette: Einstellung: Aufschlag Zukaufteile im Angebot
- Palette: Einstellung: Standardaufschlag Zukaufteile [% auf Einstand] (leer = keiner)
- Palette: Einstellung: Zentrale Zukaufartikelverwaltung
- Palette: Einstellung: Zukauf: Hinweis bei EK-Preissprung über [%] (0 = aus, z. B. 10)
- Palette: Einstellung: Zukaufteile
- Palette: Einstellung: Zukaufteile auch an eingebauten Begriffen und Normen erkennen (Schraube, washer, Niet, DIN 125 …)

## `funktion_zukauf_stamm`

Schlagworte: Artikelstamm, Zukaufartikelverwaltung

Verschwindet (0): nichts

Verdacht, noch sichtbar:
- Palette: Einstellung: Zentrale Zukaufartikelverwaltung

## `funktion_fracht`

Schlagworte: Fracht

Verschwindet (2): Palette: Reiter: Frachtkosten; Reiter: Frachtkosten

Verdacht, noch sichtbar:
- Palette: Befehl: Angebotskopf, Kalkulation und Fracht links ein-/ausklappen
- Palette: Einstellung: Angebots-Check: Mindestmarge (Gewinn am Warenwert ohne Fracht und Skonto, 0 = aus)
- Palette: Einstellung: Frachtkosten
- Palette: Einstellung: Frachtlaufzeit Ausland bis frei Haus [Arbeitstage]
- Palette: Einstellung: Frachtlaufzeit Inland bis frei Haus [Arbeitstage]
- Palette: Einstellung: Live-Frachtpreise über Schnittstellen (abgeschaltet: keine Verbindung ins Internet)
- Palette: Einstellung: Mindestpreis je Angebot netto, Ware ohne Fracht nach Skonto [€] (0 = keiner)
- Palette: Einstellung: Versandart für automatische Fracht

## `funktion_schweissen`

Schlagworte: Schweiß

Verschwindet (1): Einstellung: Schweißbaugruppen

Verdacht, noch sichtbar:
- Palette: Einstellung: Gravur: Artikelnummer auf Bleche und Rohre einer Schweißbaugruppe gravieren (Vorgabe des Häkchens im Baugruppen-Editor)
- Palette: Einstellung: STEP-Import: Spalt zwischen zwei Teilen bis [mm] gilt noch als Schweißstoß (Naht und Gravur)
- Palette: Einstellung: Schweißbaugruppen
- Palette: Einstellung: Schweißbaugruppen: Stundensatz für Rüsten, Positionieren und Wenden
- Palette: Einstellung: Schweißbaugruppen: Stundensatz für Verputzen und Schleifen
- Palette: Einstellung: Schweißbaugruppen: Vorkalkulation automatisch (Vorgabe je Baugruppe, auch beim STEP-Import: Nahtvorschläge, a-Maß nach Regel, Schweißen, Heften, Positionieren, Wenden, Verputzen, Rüsten)
- Palette: Einstellung: Schweißbaugruppen: Warnung, wenn der Spalt einer Naht größer ist als [mm]
- Palette: Einstellung: Schweißbaugruppen: a-Maß-Regel mindestens [mm] (EN 1993-1-8: 3 mm, höchstens die dünnere Wand; 0 = aus)
- Palette: Einstellung: Schweißbaugruppen: a-Maß-Regel, a = Faktor × kleinere Wanddicke (Vorschlag)

## `funktion_knick_steck`

Schlagworte: Knickrahmen, Steckverbindung

Verschwindet (1): Einstellung: Knickrahmen und Steckverbindung

Verdacht, noch sichtbar:
- Palette: Einstellung: Knickrahmen und Steckverbindung
- Palette: Einstellung: Knickrahmen: Freistich-Ø an den Spitzen des V [mm] (0 = ohne)
- Palette: Einstellung: Knickrahmen: K-Faktor der Stegwand (0,5 = Wandmitte)
- Palette: Einstellung: Knickrahmen: Knickzugabe je Knick [mm] (+ = Rohr länger)
- Palette: Einstellung: Steckverbindung: Abstand der Nase zum Eckradius je Seite [mm] (größte Nase = gerade Wandfläche − 2 × Wert)
- Palette: Einstellung: Steckverbindung: Nasen je Verbindung (1, 2 oder 4)
- Palette: Einstellung: Steckverbindung: Nasenbreite mindestens [mm] (Vorgabe halbe Wandbreite)
- Palette: Einstellung: Steckverbindung: Spiel je Seite im Schlitz [mm]
- Palette: Einstellung: Steckverbindung: neue Verbindungen bekommen eine Montagemarke (Zahl als Gravur an Schlitz und Nase)
- Palette: Einstellung: Steckverbindung: Überstand der Nase über die Aufnahme [mm]

## `funktion_materialanfrage`

Schlagworte: Materialanfrage

Verschwindet (4): Aktion: Materialliste / Materialanfrage …; Einstellung: Materialanfrage; Palette: Reiter: Materialanfragen; Reiter: Materialanfragen

Verdacht, noch sichtbar:
- Palette: Befehl: Materialanfrage (E-Mail) …
- Palette: Einstellung: Materialanfrage per E-Mail
- Palette: Einstellung: Materialanfrage: Betreff
- Palette: Einstellung: Materialanfrage: Signatur aus Outlook verwenden
- Palette: Einstellung: Materialanfrage: Text der E-Mail
- Palette: Einstellung: Materialanfrage: eigene Signatur (E-Mail-Datei; leer = Briefkopf)

## `funktion_angebot_mail`

Schlagworte: per E-Mail, Versand bestätigen

Verschwindet (2): Aktion: Angebot per E-Mail …; Einstellung: Angebot per E-Mail

Verdacht, noch sichtbar:
- Palette: Einstellung: Angebot per E-Mail
- Palette: Einstellung: Angebot per E-Mail: Betreff
- Palette: Einstellung: Angebot per E-Mail: Text
- Palette: Einstellung: Materialanfrage per E-Mail

## `funktion_nachfassen`

Schlagworte: Nachfassen

Verschwindet (2): Start: Wiedervorlage fällig; Start: nichts fällig

Verdacht, noch sichtbar:
- Palette: Einstellung: Anfragen: Rückfrage an den Kunden nachfassen nach [Arbeitstagen] ohne Antwort (0 = aus)
- Palette: Einstellung: Nachfassen und Wiedervorlage
- Palette: Einstellung: Nachfassen: Wiedervorlage nach Tagen ohne Entscheidung (0 = aus)

## `funktion_wiedervorlage`

Schlagworte: Wiedervorlage

Verschwindet (2): Start: Wiedervorlage fällig; Start: nichts fällig

Verdacht, noch sichtbar:
- Palette: Einstellung: Nachfassen und Wiedervorlage
- Palette: Einstellung: Nachfassen: Wiedervorlage nach Tagen ohne Entscheidung (0 = aus)
- Palette: Einstellung: Wiedervorlage
- Palette: Einstellung: Windows-Meldung bei Übergaben, Anfragen, Notizen und fälligen Wiedervorlagen

## `funktion_nachkalkulation`

Schlagworte: Nachkalkulation

Verschwindet (0): nichts

Verdacht, noch sichtbar:
- Palette: Einstellung: Nachkalkulation
- Palette: Einstellung: Nachkalkulation: vorbelegte Aufträge zum Prüfen zeigen ab Abweichung

## `funktion_auslastung`

Schlagworte: Auslastung

Verschwindet (2): Einstellung: Auslastung; Palette: Befehl: Maschinenauslastung …

Verdacht, noch sichtbar:
- Palette: Einstellung: Auslastung: Betriebsruhe (Tage und Zeiträume, z. B. 24.12.2026-31.12.2026; 02.10.2026)
- Palette: Einstellung: Auslastung: Laserzeit so viele Arbeitstage vor dem Liefertermin
- Palette: Einstellung: Auslastung: Stunden am Samstag
- Palette: Einstellung: Auslastung: Stunden je Arbeitstag und Maschine (Maschine leer = dieser Wert)
- Palette: Einstellung: Auslastung: nutzbarer Anteil der Schichtzeit (Wartung, Störungen)
- Palette: Einstellung: Gewinn nach Auslastung: Hinweis „Spielraum“ unter Belegung
- Palette: Einstellung: Gewinn nach Auslastung: Hinweis „voll“ ab Belegung
- Palette: Einstellung: Liefertermin-Vorschlag nach dem Plan der Rohrlaser Auslastung (Rückmeldung höchstens 3 Tage alt)
- Palette: Einstellung: Maschinenauslastung
- Palette: Einstellung: Rohrlaser Auslastung: Aufträge automatisch übergeben und Rückmeldung lesen
- Palette: Einstellung: Rohrlaser Auslastung: gemeinsamer Ordner (leer = Unterordner 'Auslastung')
- Palette: Einstellung: Stundensatz-Ermittlung: Auslastung [%]
- Palette: Einstellung: Termin nach Auslastung: Material-Lieferzeit [Arbeitstage] (0 = vorrätig)

## `funktion_reklamation`

Schlagworte: Reklamation

Verschwindet (1): Palette: Befehl: Reklamationen …

Verdacht, noch sichtbar:
- Palette: Einstellung: Reklamationen
- Palette: Einstellung: Reklamationen: Fehlerarten (eine Zeile je Fehlerart)

## `funktion_etiketten`

Schlagworte: Etikett

Verschwindet (1): Aktion: Etiketten mit QR-Code (PDF) …

Verdacht, noch sichtbar:
- Palette: Einstellung: Etiketten mit QR-Code
- Palette: Einstellung: Etiketten: Format

## `funktion_ab`

Schlagworte: Auftragsbestätigung

Verschwindet (0): nichts

Verdacht, noch sichtbar:
- Palette: Einstellung: Auftragsbestätigung
- Palette: Einstellung: Auftragsbestätigung auf Englisch: Text über den Positionen (leer = deutscher Text)
- Palette: Einstellung: Auftragsbestätigung: Nummer
- Palette: Einstellung: Auftragsbestätigung: Text über den Positionen
- Palette: Einstellung: Vorschau vor dem Speichern (Angebot, Auftragsbestätigung)

## `funktion_schnellpreis`

Schlagworte: Schnellpreis

Verschwindet (1): Palette: Befehl: Schnellpreis …

Verdacht, noch sichtbar:
- Aktion: Neue Kalkulation (Schnellpreis) …
- Palette: Einstellung: Schnellpreis
- Palette: Knopf: Neue Kalkulation (Schnellpreis) …
- Start: Neue Kalkulation (Schnellpreis) …

## `funktion_simulator`

Schlagworte: Simulator

Verschwindet (1): Palette: Befehl: Preis-Simulator …

Verdacht, noch sichtbar:
- Palette: Einstellung: Preis-Simulator und Varianten

## `funktion_vergleich`

Schlagworte: Angebotsvergleich

Verschwindet (1): Palette: Befehl: Angebote vergleichen …

Verdacht, noch sichtbar:
- Aktion: Angebotsvergleich …
- Palette: Einstellung: Angebotsvergleich
- Palette: Einstellung: Angebotsvergleich: markieren ab Abweichung Stückpreis (0 = aus)
- Palette: Einstellung: Angebotsvergleich: markieren ab Abweichung je Position [€] (0 = aus)

## `funktion_onlinepreise`

Schlagworte: Online-Preis, Onlinepreis

Verschwindet (1): Palette: Befehl: Online-Preise …

Verdacht, noch sichtbar:
- Palette: Einstellung: Online-Preise der Lieferanten
- Palette: Einstellung: Online-Preise: ungewöhnliche Preisänderung ab [%] (0 = aus)
- Palette: Einstellung: Online-Preise: veraltet nach [Tage]

## `funktion_teuerung`

Schlagworte: Teuerung

Verschwindet (0): nichts

Verdacht, noch sichtbar:
- Palette: Einstellung: Teuerungszuschlag

## `funktion_muster`

Schlagworte: Muster

Verschwindet (0): nichts

Verdacht, noch sichtbar:
- Palette: Einstellung: Abruf-Angebot: Text Muster vorab
- Palette: Einstellung: Angebots-PDF: Frist für die Serienbestellung nach Musterlieferung [Tage]
- Palette: Einstellung: Angebots-PDF: Hinweis zu Musterteilen (leer = keiner)
- Palette: Einstellung: ERP-Ablage: Muster der Angebotsnummer (regulärer Ausdruck, nur Hinweis)
- Palette: Einstellung: Musterteile
- Palette: Einstellung: Prüfplan: Preis Erstmusterprüfung je Angebot [€] (0 = nicht anbieten)

## `funktion_abruf`

Schlagworte: Abruf, Rahmen

Verschwindet (0): nichts

Verdacht, noch sichtbar:
- Einstellung: Knickrahmen und Steckverbindung
- Palette: Einstellung: Abruf-/Rahmenangebote
- Palette: Einstellung: Abruf-Angebot: Lagerzins bei bevorratetem Material [% p. a.]
- Palette: Einstellung: Abruf-Angebot: Laufzeit und Preisbindung [Monate]
- Palette: Einstellung: Abruf-Angebot: Materialklausel ab Preisänderung [%]
- Palette: Einstellung: Abruf-Angebot: Rahmenbedingungen im PDF
- Palette: Einstellung: Abruf-Angebot: Text Material bevorratet
- Palette: Einstellung: Abruf-Angebot: Text Material je Abruf (Materialklausel)
- Palette: Einstellung: Abruf-Angebot: Text Muster vorab
- Palette: Einstellung: Knickrahmen und Steckverbindung
- Palette: Einstellung: Knickrahmen: Freistich-Ø an den Spitzen des V [mm] (0 = ohne)
- Palette: Einstellung: Knickrahmen: K-Faktor der Stegwand (0,5 = Wandmitte)
- Palette: Einstellung: Knickrahmen: Knickzugabe je Knick [mm] (+ = Rohr länger)
- Palette: Reiter: Rahmenaufträge
- Reiter: Rahmenaufträge

## `funktion_erp_preise`

Schlagworte: ERP-Preis, Materialpreise aus, Preise aus ERP

Verschwindet (1): Einstellung: ERP-Preisimport

Verdacht, noch sichtbar:
- Palette: Einstellung: ERP-Preise: Ausreißer ab Abweichung vom Median
- Palette: Einstellung: ERP-Preise: Werkstoff je Profil nach dem Einkauf vorwählen (STEP-Import)
- Palette: Einstellung: ERP-Preise: Zeitraum der Käufe [Monate]
- Palette: Einstellung: ERP-Preise: direkt einsetzen bei Stangenzahl ± [Stangen]
- Palette: Einstellung: ERP-Preise: direkt einsetzen, wenn der Kauf höchstens so alt ist [Tage]
- Palette: Einstellung: Materialpreise aus ERP-CSV

## `funktion_maschinenvergleich`

Schlagworte: Maschinenvergleich

Verschwindet (0): nichts

Verdacht, noch sichtbar:
- Palette: Einstellung: Maschinenvergleich automatisch

## `funktion_schnellimport`

Schlagworte: Schnellimport

Verschwindet (1): Einstellung: STEP-Import: Schnellimport

Verdacht, noch sichtbar:
- Palette: Einstellung: Schnellimport STEP (ohne 3D)

## `funktion_co2`

Schlagworte: CO2, CO₂

Verschwindet (0): nichts

Verdacht, noch sichtbar:
- Palette: Einstellung: CO₂-Bilanz (intern)
- Palette: Einstellung: CO₂-Bilanz: Leistung der Maschine, wenn dort keine steht [kW]
- Palette: Einstellung: CO₂-Bilanz: Strommix [kg CO₂ je kWh]

## `funktion_lernen`

Schlagworte: Lernen, Lernzentrale

Verschwindet (1): Palette: Befehl: Produktionsdaten-Intelligenz …

Verdacht, noch sichtbar:
- Palette: Befehl: Lernzentrale …
- Palette: Einstellung: Lernen und selbst anwenden
- Palette: Einstellung: Maschinendaten: Ordner der gefertigten LST- und BPF-Dateien fürs Lernen (leer = aus)

## `funktion_regelvorschlaege`

Schlagworte: Regelvorschl, Vorschläge aus Hand

Verschwindet (0): nichts

Verdacht, noch sichtbar:
- Palette: Einstellung: Vorschläge aus Handeinträgen

## `funktion_preis_hinweise`

Schlagworte: Preis-Hinweis, Preishinweis, Termin-Hinweis

Verschwindet (0): nichts

Verdacht, noch sichtbar:
- Palette: Einstellung: Preis- und Termin-Hinweise

## `funktion_chance`

Schlagworte: Auftragschance

Verschwindet (0): nichts

Verdacht, noch sichtbar:
- Palette: Einstellung: Auftragschance

## `auftraege_aktiv`

Schlagworte: Auftrag, Aufträge, Auswertung, Produktion, Rahmenauftr

Verschwindet (6): Palette: Reiter: Aufträge; Palette: Reiter: Auswertung; Palette: Reiter: Produktion; Reiter: Aufträge; Reiter: Auswertung; Reiter: Produktion

Verdacht, noch sichtbar:
- Aktion: Auftrag übergeben …
- Aktion: Aufträge (grau: Diese Seite ist ausgeschaltet oder für diesen Benutzer nicht freigegeben)
- Aktion: Auswertungen (grau: Diese Seite ist ausgeschaltet oder für diesen Benutzer nicht freigegeben)
- Aktion: Produktion (grau: Diese Seite ist ausgeschaltet oder für diesen Benutzer nicht freigegeben)
- Aktion: Produktionsstatus
- Palette: Befehl: Angebots-Auswertung …
- Palette: Befehl: Aufträge des Kunden
- Palette: Befehl: Produktionsdaten-Intelligenz …
- Palette: Einstellung: Auftragsbestätigung
- Palette: Einstellung: Auftragsbestätigung auf Englisch: Text über den Positionen (leer = deutscher Text)
- Palette: Einstellung: Auftragsbestätigung: Nummer
- Palette: Einstellung: Auftragsbestätigung: Text über den Positionen
- Palette: Einstellung: Auftragschance
- Palette: Einstellung: Gewinn gestaffelt: Grenze 1 bis Auftragswert [€]
- Palette: Einstellung: Gewinn gestaffelt: Grenze 2 bis Auftragswert [€]
- Palette: Einstellung: Gewinn gestaffelt: Grenze 3 bis Auftragswert [€]
- Palette: Einstellung: Gewinn gestaffelt: Grenze 4 bis Auftragswert [€]
- Palette: Einstellung: Kanten: Rüsten je Auftrag [€]
- Palette: Einstellung: Letzte Auftragsnummer (AU-Jahr-Zähler)
- Palette: Einstellung: Mindestauftragswert als eigene Zeile „Mindermengenzuschlag“ zeigen
- Palette: Einstellung: Nach „Beauftragt“ gleich in Auftrag übernehmen (Zusammenfassung zeigen)
- Palette: Einstellung: Nachkalkulation: vorbelegte Aufträge zum Prüfen zeigen ab Abweichung
- Palette: Einstellung: Palettenscheine an die Werkstattpapiere anhängen (beauftragte Angebote)
- Palette: Einstellung: Produktionsschritte (Vorlage der Arbeitsgänge, ein Schritt je Zeile)
- Palette: Einstellung: Reiter Fertigung verwenden (Status beauftragter Angebote)
- Palette: Einstellung: Rohrlaser Auslastung: Aufträge automatisch übergeben und Rückmeldung lesen
- Palette: Einstellung: Rüsten Drehen je Auftrag [min]
- Palette: Einstellung: Rüsten Fräsen je Auftrag [min]
- Palette: Einstellung: Rüsten und Programmieren Blechlaser je Auftrag [€]
- Palette: Einstellung: Schnittstelle beim Beauftragen: Programm oder Skript (leer = aus)
- Palette: Einstellung: Seite Aufträge verwenden (Angebot in Auftrag übernehmen, Auftragsverwaltung)
- Palette: Einstellung: Vorschau vor dem Speichern (Angebot, Auftragsbestätigung)
- Palette: Reiter: Rahmenaufträge
- Reiter: Rahmenaufträge
- Start: Aufträge (90 Tage)

## `versand_aktiv`

Schlagworte: Lieferschein, Palettenschein, Versand

Verschwindet (2): Palette: Reiter: Versand; Reiter: Versand

Verdacht, noch sichtbar:
- Einstellung: Versand und Paletten
- Palette: Einstellung: Absender-PLZ (Versandort)
- Palette: Einstellung: Paketversand: höchstens so viele Pakete je Sendung, darüber Palette (0 = keine Grenze)
- Palette: Einstellung: Palettenschein: Arbeitsschritte (je Zeile 'Gruppe: Schritt')
- Palette: Einstellung: Palettenscheine an die Werkstattpapiere anhängen (beauftragte Angebote)
- Palette: Einstellung: Reiter Versand und Palettenbegleitschein verwenden
- Palette: Einstellung: Versandart für automatische Fracht

## `fertigung_aktiv`

Schlagworte: Fertigung

Verschwindet (2): Palette: Reiter: Fertigung; Reiter: Fertigung

Verdacht, noch sichtbar:
- Einstellung: Fertigung
- Palette: Einstellung: Eilzuschlag Stufe 1 (auf die Fertigung)
- Palette: Einstellung: Fertigungsstatus (je Zeile ein Status, in dieser Reihenfolge)
- Palette: Einstellung: Reiter Fertigung verwenden (Status beauftragter Angebote)
- Palette: Einstellung: Zuschlag Fertigung

## `lager_aktiv`

Schlagworte: Lager

Verschwindet (2): Palette: Reiter: Lager; Reiter: Lager

Verdacht, noch sichtbar:
- Aktion: Lager (grau: Diese Seite ist ausgeschaltet oder für diesen Benutzer nicht freigegeben)
- Einstellung: Lager
- Palette: Einstellung: Abruf-Angebot: Lagerzins bei bevorratetem Material [% p. a.]
- Palette: Einstellung: Füllteile auf Lager (je Zeile Artikel; Profil-ID; Werkstoff-ID; Länge; höchstens Stück)
- Palette: Einstellung: Materialbestand verwenden (Reiter Lager)
- Palette: Einstellung: Reststücke und Lagerstangen: Wert in Prozent des Materialpreises
- Palette: Einstellung: Reststücke verwalten (lagern und wieder einplanen)
- Palette: Einstellung: Reststücke: kürzester Rest, der ins Lager kommt [mm]
- Palette: Einstellung: Verschachtelung automatisch: € je Teil, das auf einen fertigen Satz wartet (Zwischenlager, höchster Stand)

## `reste_aktiv`

Schlagworte: Reste, Restelager, Reststück

Verschwindet (0): nichts

Verdacht, noch sichtbar:
- Palette: Einstellung: Reststücke und Lagerstangen: Wert in Prozent des Materialpreises
- Palette: Einstellung: Reststücke verwalten (lagern und wieder einplanen)
- Palette: Einstellung: Reststücke: kürzester Rest, der ins Lager kommt [mm]
- Palette: Einstellung: Reststücke: verwertbar erst, wenn nach Endbeschnitt und Greiferrest so viel bleibt [mm]

## `anfragen_verwaltung`

Schlagworte: Anfragen, Outlook

Verschwindet (3): Palette: Knopf: Anfragen; Palette: Reiter: Anfragen; Reiter: Anfragen

Verdacht, noch sichtbar:
- Aktion: Anfragen (grau: Diese Seite ist ausgeschaltet oder für diesen Benutzer nicht freigegeben)
- Palette: Einstellung: Anfrage-Karte: offene Anfragen sortieren nach
- Palette: Einstellung: Anfragen ohne STEP (nur PDF, DXF, ohne Anhang) in die Liste und als Angebot ohne Positionen
- Palette: Einstellung: Anfragen: Rückfrage an den Kunden nachfassen nach [Arbeitstagen] ohne Antwort (0 = aus)
- Palette: Einstellung: Materialanfrage: Signatur aus Outlook verwenden
- Palette: Einstellung: Neue Anfragen automatisch zuweisen (gemeinsamer Ordner)
- Palette: Einstellung: Neue Anfragen im Hintergrund vormessen (Teile, Profile, Richtpreis)
- Palette: Einstellung: Offene Anfragen dauerhaft unten rechts über der Taskleiste anzeigen (wenn das Programm nicht im Vordergrund ist)
- Palette: Einstellung: Windows-Meldung bei Übergaben, Anfragen, Notizen und fälligen Wiedervorlagen
- Palette: Reiter: Materialanfragen
- Reiter: Materialanfragen
- Start: Anfragen

## `rahmen_aktiv`

Schlagworte: Abruf, Rahmenauftr

Verschwindet (2): Palette: Reiter: Rahmenaufträge; Reiter: Rahmenaufträge

Verdacht, noch sichtbar:
- Palette: Einstellung: Abruf-/Rahmenangebote
- Palette: Einstellung: Abruf-Angebot: Lagerzins bei bevorratetem Material [% p. a.]
- Palette: Einstellung: Abruf-Angebot: Laufzeit und Preisbindung [Monate]
- Palette: Einstellung: Abruf-Angebot: Materialklausel ab Preisänderung [%]
- Palette: Einstellung: Abruf-Angebot: Rahmenbedingungen im PDF
- Palette: Einstellung: Abruf-Angebot: Text Material bevorratet
- Palette: Einstellung: Abruf-Angebot: Text Material je Abruf (Materialklausel)
- Palette: Einstellung: Abruf-Angebot: Text Muster vorab

## `austausch_aktiv`

Schlagworte: Austausch

Verschwindet (2): Palette: Reiter: Austausch; Reiter: Austausch

Verdacht, noch sichtbar:
- Aktion: Dateien im Austausch
- Palette: Einstellung: Seite Austausch verwenden (gemeinsame Dateien, Zuordnung, Aufgaben, Versionen)
