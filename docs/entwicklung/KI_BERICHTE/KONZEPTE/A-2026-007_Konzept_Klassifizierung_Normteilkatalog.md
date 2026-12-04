# KONZEPT A-2026-007: Bauteilklassifizierung, manuelle Korrektur und Normteilkatalog

| Feld | Inhalt |
|---|---|
| Auftrag | A-2026-007 ([Auftragsdatei](../../KI_AUFTRAEGE/CLAUDE/A-2026-007_STEP-Bauteilerkennung_und_Normteilkatalog.md)) |
| Grundlage | [Phase-0-Bericht](../ANALYSEN/A-2026-007_Phase0_Audit_STEP_Erkennung.md), Befunde B01–B13 |
| Stand | `main` `413e514`, Version 0.9.625, Schema 109, STEP-JSON 1.31 |
| Verfasser / Datum | Claude / 03.12.2026 |
| Status | **Entwurf zur Freigabe**. Entscheidungen E1–E7 in Kapitel 10 |

## 1. Grundsätze

1. **Kein zweites Erkennungssystem.** Messung, Pool der Arten (`alternative`, `arten`), Regelliste und
   Zukauf-Einordnung bleiben. Das Konzept legt eine Klassifizierungsschicht darüber, die ihre Werte aus diesen Daten
   ableitet und von Hand überschrieben werden kann.
2. **Drei Fragen getrennt:** Was ist das Teil geometrisch (Klasse, Unterart)? Wie wird es gefertigt
   (Fertigungsart)? Wie wird es beschafft (Beschaffungsart)? Keine Antwort legt eine andere fest.
3. **Messung bleibt unverändert.** Eine Klassifizierungsänderung ändert nie Geometrie, Netz oder Konturen
   (Grundregel 100 % STEP). Eine andere Art nutzt eine andere vorhandene oder nachgemessene Messung.
4. **Ehrliche Zustände** statt Prozent: sicher, wahrscheinlich, prüfen, mehrdeutig, nicht messbar, Näherung.
5. **Keine erfundene Norm, keine erfundenen Normmaße.** Der Katalog liefert Maße nur mit Quelle.
6. **Hand geht vor Automatik**, immer reversibel und protokolliert.
7. Bestehende Regeln bleiben: Gravur-Rohr nie automatisch Frästeil, Sattelschnitt-Rohr kein Drehteil, Halfenschiene
   nie Rechteckrohr, mehrere Teile nie automatisch Satz, Normteil laut Name nicht voll messen (mit Formprüfung, E2),
   alles offline.

## 2. Datenmodell der Klassifizierung

### 2.1 Begriffe

| Feld | Werte (Start) | Herkunft |
|---|---|---|
| `klasse` | Rohr/Profil, Blech/Kantteil, Drehteil, Frästeil, Normteil, Zukaufteil, Unbekannt | aus Messart + Normteil-Einordnung |
| `unterart` | je Klasse (2.2) | aus Kennwerten der Messung bzw. Katalog |
| `fertigungsart` | Rohrlaser, Blechlaser, Blechlaser + Abkanten, Drehen, Fräsen, Dreh-Fräsen, keine (Zukauf) | Vorgabe je Unterart, änderbar |
| `beschaffung` | Eigenfertigung, Zukauf Dreh-/Frästeil, Zukauf Blech, Normteil aus Katalog, Normteil ohne Katalog, allgemeines Zukaufteil, Beistellung Kunde | Vorgabe je Klasse, änderbar |
| `status` | sicher, wahrscheinlich, prüfen, mehrdeutig, nicht messbar, Näherung | Regel bzw. Hand |
| `quelle` | Messung, Regel `<Name>`, Katalog, gelernt (Kunde/global), von Hand | |
| `kandidaten` | Liste je Kandidat: klasse, unterart, Messvariante (Gruppe im Pool), Gründe, Gegengründe, fehlende Werte | Regeln + Pool |
| `katalog` | {id, version, bezeichnung, abweichungen{parameter: (soll, ist, tol)}, alternativen[]} oder leer | Kapitel 6 |
| `hand` | {klasse, unterart, fertigungsart, beschaffung, werte{feld: wert}} oder leer | Prüfdialog / 3D |
| `verlauf` | Liste {zeit, kuerzel, feld, alt, neu, grund, umfang} | jede Handänderung |

Die heutige **Messart** (`art_gruppe`: Blech, Rohr/Profil, Dreh-/Frästeil) bleibt als technischer Schlüssel, welche
Messung im Pool gilt. Zuordnung: Rohr/Profil → Messart Rohr/Profil; Blech/Kantteil → Blech; Drehteil/Frästeil →
Dreh-/Frästeil; Normteil/Zukaufteil → die gemessene Art (Geometrie bleibt sichtbar, Übernahme über Katalog/Zukauf).

### 2.2 Unterarten und woraus sie abgeleitet werden

| Klasse | Unterarten | Ableitung aus vorhandenen Kennwerten |
|---|---|---|
| Rohr/Profil | Rundrohr, Quadratrohr, Rechteckrohr, Ovalrohr, U/C/L/T, I/H, Flachstahl, Rund-/Vierkantvoll, Halfenschiene, Sonderprofil, Biegerohr/Knickrahmen | `profilform`, `normprofil`, `biegerohr`, `knick_schenkel` (heute schon vorhanden) |
| Blech/Kantteil | ebenes Blech, Laserteil aus Blech, Kantteil, Sonderkantteil (≥ 3 Biegeachsen oder Rückkantung) | `bauteiltyp`, Biegezonen der Abwicklung (`blech.abwicklung`) |
| Drehteil | allgemein, Welle, Stufenwelle, Drehbund, Bundbuchse, Buchse/Hülse, Flansch, Ring | `drehfraes.durchmesser_liste`, `kennwerte.aussen/innen` (d, l je Abschnitt), Bohrungen, Verhältnis L/D (2.3) |
| Frästeil | allgemein, Fräsblock, Platte mit Taschen, Winkelblock, Sonderfrästeil | `drehfraes.merkmale` (Tasche, Absatz, Bohrungen mehrere Richtungen, L-Profil dick) |
| Normteil | Katalog-Unterkategorie (Sechskantschraube, Zylinderschraube …) | Katalogtreffer bzw. Zukauf-Kategorie |

### 2.3 Regeln Drehteil-Unterarten (Vorschlag, wird mit Testteilen belegt)

- **Welle**: ein Außen-Ø, kein Innen-Ø, L ≥ 2 × D. **Stufenwelle**: ≥ 2 Außen-Ø nacheinander abnehmend oder
  zunehmend, kein Bund, der beidseitig niedriger ist.
- **Drehbund**: ein Außenabschnitt ist auf beiden Seiten von kleineren Durchmessern umgeben (Bund mittig) oder ein
  Endabschnitt mit Ø ≥ 1,3 × Schaft-Ø und Länge ≤ 0,5 × Schaft-Ø; ohne Bohrung.
- **Bundbuchse**: wie Drehbund am Ende, mit durchgehender Bohrung.
- **Buchse/Hülse**: ein Außen-Ø, ein Innen-Ø, L ≤ 3 × D (heute „kurzes dickwandiges Rohr“).
- **Flansch**: L ≤ 0,3 × D, Bohrung mittig und Lochkreis aus ≥ 3 gleichen Achsbohrungen. **Ring**: L ≤ 0,3 × D,
  eine Bohrung, kein Lochkreis.
- Flansch und Ring sind **mehrdeutig** zwischen Drehteil und Laserteil aus Blech (Stichprobe: heute Blech): Status
  „mehrdeutig“, Hauptvorschlag bleibt wie heute, beide Kandidaten stehen in der Auswahl.
- Querbohrung, Schlüsselfläche, Gewinde bleiben Zusatzmerkmale, ändern die Unterart nicht.
- Rohr mit Kopfplatte bleibt Regel R3/L1 (Rohr mit Anbauteil), wird nie Flansch.

### 2.4 Wo die Daten liegen

| Stelle | Inhalt | Format | Wann |
|---|---|---|---|
| Messprogramm | `kandidaten` (Regel, Gründe, Gegengründe, fehlende Werte) | STEP-JSON **1.32** (nur Felder dazu) + Spalte `klassifizierung` | P3 (vorher berechnet das Programm sie aus Pool und `art_grund`) |
| Programm, Speicher | `klasse`, `unterart`, … `hand`, `verlauf`, `eingaben_je_art` | Messwert-Merker `_klasse` (dict) | P1 |
| Angebotsposition | Schnappschuss: klasse, unterart, quelle (automatisch/Katalog/Hand), katalog-id + version, Abweichungen | `technik` JSON (wie `step_herkunft`), kein Schema | P1/P2 |
| Lernen | Entscheidungen je Kunde, global nur freigegeben | Tabelle `gelernt` (vorhanden, `lernen.py`) | P4 |
| Normteilkatalog | Familien, Varianten, Aliasse, Verlauf | neue Tabellen, Schema 110 | P2 |

Die Spalten `bauteiltyp`/`profilform` und alle heutigen Merker bleiben, damit `uebernehmen`, Rechner, 3D und Tests
unverändert weiterlaufen; `_klasse` ist eine zusätzliche Schicht.

## 3. Manuelle Klassifizierung im Prüfdialog und in der 3D-Ansicht

### 3.1 Bedienung

- Spalte **Art** bleibt, zeigt künftig „Klasse – Unterart“ und das Zustandssymbol. Klick öffnet die zweistufige
  Auswahl: erst Klasse (alle sechs, auch ohne Messung), dann Unterart (nur passende, „andere …“ zeigt alle).
- Neues Fenster **„Klassifizierung …“** (Kontextmenü, Doppelklick auf das Symbol): oben Ursprung (automatisch:
  Klasse, Regel, Gründe), Kandidaten mit Gründen/Gegengründen, Katalogtreffer; Mitte die Messwerte der gewählten Art
  (gemessen, Näherung oder von Hand, jeweils markiert) mit Eingabefeldern nach 7.3 des Auftrags; unten Fertigungsart,
  Beschaffung, Umfang (3.5), Grund (Freitext), Knöpfe „Übernehmen“, „Letzte Änderung zurücknehmen“, „Automatische
  Erkennung wiederherstellen“.
- Überschreiben eines gemessenen Werts zeigt den Messwert daneben und den Hinweis „überschreibt STEP-Wert“.
- Die Zukaufteil-Liste („Zukaufteile …“) wird Teil dieses Fensters für Normteile (bestätigen, anderen Katalogeintrag,
  allgemeines Zukaufteil, Fertigungsteil, Zuordnung verwerfen, Katalogeintrag anlegen).

### 3.2 Ablauf bei einer Klasse ohne Messung (Auftrag 7.2)

1. Messung dieser Art im Pool vorhanden → verwenden.
2. Nicht vorhanden, STEP-Datei und Körper bekannt (`_pfad`, `koerper`, wie heute `step_herkunft`) → **gezielte
   Nachmessung**: STEP-Import.exe mit neuer Option `--nur-art <Gruppe> --koerper <n>` (im Lesezwischenspeicher meist
   ohne erneutes Einlesen), im Hintergrund wie `nachmessung.py`, mit Zeitlimit. Fehler bleiben je Körper isoliert.
3. Nachmessung nicht möglich → **Näherung** aus dem Hüllquader bzw. von Hand eingegebenen Maßen, Status „Näherung“,
   fehlende Werte als Liste; gelb, nicht ohne Haken übernehmbar.
4. Nicht einmal eine Näherung (keine Hülle) → Klasse wird gemerkt, Status „manuelle Klassifizierung – Messung
   unvollständig“, Teil bleibt rot.

### 3.3 Normteil laut Name (B03–B05, Patrick-Regel 01.12.2026)

- Vor dem Überspringen der Messung prüft das Messprogramm mit den schon gelesenen Flächen (`step_drehfraes.flaechen`,
  kostet Millisekunden) nur die **Grundform der Kategorie**: Schraube/Bolzen = Hauptzylinder plus Kopf auf derselben
  Achse; Mutter = Sechskant/Vierkant um Bohrung; Scheibe/Ring = flacher Ring; Stift = ein Zylinder; Lager = Ringe
  koaxial; Kugel = Kugelflächen. Widerspricht die Form (Platte „DIN 933“), wird **voll gemessen**, Grund
  „Name nennt DIN 933, Form passt nicht“ (Status prüfen). Entscheidung E2.
- Wählt Patrick für ein nur laut Name erkanntes Normteil „Fertigungsteil“, startet die Nachmessung aus 3.2; bis sie
  fertig ist, steht das Teil als „wird nachgemessen“. Damit entfällt die heutige Sperre (`kann_fertigung`).
- Prüfdialog und 3D-Ansicht nutzen **dieselbe** Funktion für den Klassenwechsel (heute zwei: `step_dialog` und
  `step_viewer.art_setzen`). Ergebnis und Zustand stimmen immer überein (B05).

### 3.4 Reversibel und verlustfrei (Auftrag 7.4)

- Originalmessung bleibt unverändert im Pool (heute schon), die Hand-Werte stehen getrennt in `_klasse.hand`.
- **Eingaben je Art** (`_klasse.eingaben_je_art[Gruppe]`: Werkstoff, Profil, Haken, Blech-Artikel) werden beim
  Wechsel gesichert und beim Zurückwechseln wiederhergestellt (B09). Neu vorbelegt wird nur, was für die neue Art
  noch nie eingegeben wurde.
- Verlauf je Teil mit Kürzel, Zeit, alt, neu, Grund, Umfang; „Letzte Änderung zurücknehmen“ geht ihn rückwärts.
- „Automatische Erkennung wiederherstellen“ löscht `hand`, setzt die gemessene Art und die Eingaben dieser Art.
- Beim Neuaufbau des Dialogs, bei anderer Datei oder erneuter Vorschau bleibt `_klasse` (Speicher wie heute). Beim
  **erneuten Import** in dasselbe Angebot kommt die Handentscheidung über den Schnappschuss der Position zurück
  (Schlüssel: Datei-SHA aus dem Lesezwischenspeicher + Körpernummer + Fingerabdruck v2), nicht über das globale Lernen.
- Automatische Erkennung überschreibt nie eine Handentscheidung; widerspricht sie, steht ein Hinweis da.
- Hüllquader-Näherungen behalten ihr Kennzeichen in jedem Pfad (Nachregel Klotz, Normteil laut Name; B03, B11).

### 3.5 Umfang einer Änderung (Auftrag 7.5)

Auswahl im Fenster: **nur dieses Teil**, **alle gleichen Körper dieser Baugruppe** (heute schon eine Zeile =
`gleiche_teile`, dort identische Geometrie bis 0,2 mm), **markierte Zeilen** (nur, wenn Fingerabdruck v2 gleich,
sonst Liste der abweichenden mit Grund), **künftige Importe** = Lernregel-Vorschlag (3.6). Gleicher Name oder
ähnliche Hülle allein genügt nie.

### 3.6 Lernen v2 (Auftrag Kapitel 8, Befunde B07/B08)

- **Fingerabdruck v2** (Messprogramm, lage- und drehunabhängig): Hülle in Hauptachsenlage, Volumen, Oberfläche,
  Flächenzahl je Flächenart (wie `step_drehfraes.fingerabdruck`), **Hauptträgheitsmomente** (unterscheiden die
  Bohrungslage aus B07) und ein **Händigkeitszeichen** (Vorzeichen des dritten Moments entlang der Hauptachsen;
  unterscheidet gespiegelte Teile). Version im Schlüssel. Test: die drei Platten aus B07 bekommen drei Schlüssel,
  verschobene/gedrehte Kopien denselben.
- Gespeichert in der vorhandenen Tabelle **`gelernt`** (`lernen.py`: Art, Kunde, Schlüssel, Wert, Zähler, angewendet,
  zurückgenommen, Kürzel, Status), neue Arten `step_klasse`, `step_zukauf`, `step_katalog`. **Standard je Kunde**,
  global erst nach ausdrücklicher Freigabe in der Lernzentrale (E4). Kein neues Schema.
- Eine einzelne Korrektur wirkt sofort nur auf dieses Angebot; als Regel für künftige Importe gilt sie nach Bestätigung
  im Fenster („für diesen Kunden merken“) oder nach `SCHWELLE` gleichen Entscheidungen (wie Zusatzarbeiten).
- Angewendete Regeln stehen in der Hinweisspalte mit Datum, Kürzel und Häufigkeit; nach `VERLERNEN_AB` Rücknahmen ist
  die Regel verlernt (vorhandene Logik). Die Lernzentrale zeigt Trefferquote und Korrekturquote.
- Altbestand `step_art_gelernt`/`step_zukauf_gelernt`: wird weiter gelesen, als „alt (global)“ angezeigt und bei der
  nächsten gleichen Entscheidung in die Tabelle übernommen. Kein stilles Löschen.

### 3.7 3D-Ansicht

Farbe und Legende je Klasse (Blau Kantteil wie heute, neue Farben für Drehteil/Frästeil/Normteil), geänderte Teile mit
Rand „von Hand“, alle Teile derselben Änderung kurz hervorgehoben. Dreh-/Frästeile zeigen Achse und Hauptmaße,
Normteile Katalogmaße neben den gemessenen. Vorher-Nachher-Bilder gehören zum PR (AGENTS.md 4).

## 4. Normteilkatalog: Datenmodell

### 4.1 Abgrenzung zu den vorhandenen Zukaufartikeln

Heute sind Normteile Zukaufartikel vom Typ „Normteil“ mit Merkmalen Norm, Größe, Länge, Festigkeit, Oberfläche
(`normteil.py`, PART-004) und Gleichwertigkeiten DIN ↔ ISO (`normteil.GLEICH`). Das bleibt der **Einkauf** (Preis,
Lieferant). Der Katalog ist die **technische Referenz** (Geometrie, Toleranzen, Aliasse) und verweist auf den
Zukaufartikel. Ein Katalogeintrag ohne Artikel ist erlaubt (Preis fehlt → wie heute „EK eintragen“).

### 4.2 Tabellen (Schema 110)

| Tabelle | Felder |
|---|---|
| `normteil_familie` | `id` (unveränderlich, „NF-000001“), `kategorie`, `unterkategorie`, `normfamilie` (DIN/EN/ISO/Werk), `normnummer`, `normteil_nr` (Teil/Blatt), `ausgabe`, `bezeichnung`, `geometrieklasse`, `parameter_def` (JSON: Liste {name, einheit, toleranz_plus, toleranz_minus, pflicht}), `gleichwertig` (Liste Familien-IDs, z. B. DIN 933 ↔ ISO 4017), `status` (aktiv/veraltet/ersetzt/gesperrt), `ersetzt_durch`, `quelle`, `quelle_nachweis`, `bearbeiter`, `geaendert`, `version` |
| `normteil_variante` | `id` („NV-000001“), `familie_id`, `groesse` (M8x20, Ø10, 6204), `parameter` (JSON {Parametername: Wert}, z. B. d, l, s, k je nach Familie), `toleranzen` (JSON, überschreibt die der Familie), `werkstoff`, `festigkeit`, `oberflaeche`, `artikel_id` (→ `zukauf_artikel`), `status`, `quelle`, `geaendert`, `version` |
| `normteil_alias` | `id`, `familie_id` oder `variante_id`, `text`, `art` (Norm-Schreibweise, Handelsname, Kundenbezeichnung, Lieferanten-Nr.) |
| `normteil_referenz` | `id`, `variante_id`, `fingerabdruck` (v2), `step_sha`, `step_datei` (Kopie im Datenordner), `geprueft_von`, `geprueft_am` |
| `normteil_verlauf` | `id`, `tabelle`, `datensatz_id`, `alt` (JSON), `neu` (JSON), `kuerzel`, `zeit`, `grund` (auch Zusammenführen von Dubletten) |

Versionierung: jede Änderung erhöht `version` des Datensatzes und schreibt `normteil_verlauf`. Der **Katalogstand**
ist die höchste Version aller Datensätze; er steht im Matching-Zwischenspeicher-Schlüssel und im Schnappschuss der
Angebotsposition. Bestätigte Angebote behalten Bezeichnung, Maße und Katalogstand der Übernahme (keine rückwirkende
Änderung); beim Öffnen weist ein Hinweis auf einen neueren Stand hin.

Teilen: wie Stammdaten über den gemeinsamen Ordner bzw. den Server (`teilen.GETEILT`), Serverbetrieb mit zentraler
Tabelle. Der Server rechnet nicht: Matching nur am Arbeitsplatz.

Migration 109 → 110: nur neue Tabellen; vorhandene Zukaufartikel Typ Normteil werden **nicht** automatisch zu
Varianten (ihre Maße fehlen). Die Katalogpflege bietet „aus Zukaufartikeln übernehmen“ an: Familie/Größe aus den
Merkmalen, Geometrieparameter leer, Status „Maße fehlen“. Rückweg: ältere Versionen ignorieren die Tabellen; vor der
Hebung die übliche Sicherung; die Tabellen lassen sich ohne Folgen für andere Daten wieder leeren.

### 4.3 Pflegeoberfläche „Normteilkatalog“ (Stammdaten)

Suchen/Filtern (Kategorie, Norm, Größe, Status, ohne Maße), Familie und Varianten in zwei Listen, Parameter mit
Toleranzen als Tabelle, Aliasse, Artikelzuordnung (Auswahl aus Zukaufartikeln), Status setzen (veraltet/ersetzt durch),
Referenz-STEP zuordnen (misst den Fingerabdruck und zeigt Abweichungen zu den Parametern), „aus geprüftem Treffer
anlegen“ (aus dem Klassifizierungsfenster), Dubletten finden (gleiche Norm/Größe oder gleicher Fingerabdruck) und
zusammenführen mit Verlauf, Import/Export CSV und JSON mit Prüfung (Pflichtfelder, Einheiten, doppelte IDs,
Toleranzen positiv) und Vorschau wie der ERP-Stammdaten-Import. Recht: anlegen/ändern nur mit Stammdaten-Recht.

## 5. Startumfang des Katalogs

Struktur sofort vollständig nach Auftrag 6.3 (Familien als Einträge **ohne** Maße, Status „Maße fehlen“). Maße nur
aus nachweisbaren Quellen (Kapitel 7). Priorität für die erste Befüllung, bis Patrick die tatsächlich genutzten
Teile nennt (E5):

| Priorität | Familien | Größen |
|---|---|---|
| 1 | Sechskantschraube ISO 4017/4014 (DIN 933/931), Zylinderschraube ISO 4762 (DIN 912), Sechskantmutter ISO 4032 (DIN 934), Scheibe ISO 7089/7090 (DIN 125), große Scheibe ISO 7093 (DIN 9021), Senkschraube ISO 10642 (DIN 7991) | M5–M16 |
| 2 | selbstsichernde Mutter ISO 7040 (DIN 985), Flanschmutter, Einpressmutter, Nietmutter, Blindniet ISO 15983 (Werksnorm-Liste), Zylinderstift ISO 8734, Spannstift ISO 8752, Sicherungsring DIN 471/472, Passfeder DIN 6885 | gängige |
| 3 | Rillenkugellager 60xx/62xx/63xx, Gehäuselager UC/UCF, Gewindestange DIN 976, Kugeln, Schmiernippel | gängige |

Zuerst ausgewertet werden die vorhandenen Daten: Zukaufartikel Typ Normteil (Norm/Größe aus den Merkmalen),
Prüfsammlung (`Prüfsammlung/korrekturen.jsonl`), gelernte Zukauf-Entscheidungen. Daraus entsteht eine Liste „häufig
genutzt“, die Patrick bestätigt.

## 6. Geometrie- und Maßabgleich

### 6.1 Merkmale aus der Messung (ohne neue Geometrierechnung, Flächen aus `step_drehfraes.flaechen`)

| Familie | Gemessene Parameter | Kennzeichen der Form |
|---|---|---|
| Sechskantschraube | Schaft-Ø d, Länge l (ohne Kopf), SW s, Kopfhöhe k | Hauptzylinder, ein Sechskant am Ende, Stirnfläche |
| Zylinderschraube | d, l, Kopf-Ø dk, Kopfhöhe k, Innensechskant s und Tiefe t | Kopfzylinder, sechs Innenebenen um die Achse |
| Senkschraube | d, l, Kopf-Ø dk, Kegelwinkel | Kegel 90° zwischen Kopf und Schaft |
| Sechskantmutter | Bohrungs-Ø, s, m | Sechskant um Bohrung (vorhanden: `_mutter`) |
| Scheibe | d1 (innen), d2 (außen), h | flacher Ring (heute Blech-Vorschlag) |
| Stift | d, l, Fase | ein Zylinder, glatt |
| Sicherungsring | Ring mit Öffnung und Ösen | offener Ring, Dicke |
| Lager | d, D, B | koaxiale Ringe, oft mehrere Körper (Baugruppe) |
| Kugel | Ø | nur Kugelflächen (vorhanden) |
| Passfeder | b, h, l | Quader mit zwei Halbzylinder-Enden |

Modelle zeigen Gewinde meist vereinfacht: der Schaft-Ø gilt als Nenn-Ø (Toleranz je Familie), Muttern haben Bohrung =
Nenn-Ø oder Kernloch-Ø; beide Fälle stehen als Parameter-Variante in der Familie, nicht als pauschale Toleranz.

### 6.2 Ablauf

1. **Vorfilter**: Grundform (Tabelle 6.1) und Hülle → Kandidatenfamilien (Index nach Kategorie und gerundetem
   Haupt-Ø).
2. **Parametervergleich** je Variante mit den Toleranzen der Variante bzw. Familie; je Parameter Abweichung und
   „in Toleranz“. Fehlender Parameter in der Messung = nicht geprüft (zählt nicht als Treffer).
3. **Name/Norm/Artikelnummer** (vorhandene Funktionen `zukaufteile.norm`, `groesse_im_namen`, `normteil.merkmale`,
   Aliasse) als eigene Beweisquelle.
4. **Stufe** (Auftrag 6.5): 1 exakt (Name eindeutig, Maße widersprechen nicht) · 2 geometrisch (genau eine Variante
   in Toleranz, Name generisch) · 3 kombiniert · 4 mehrdeutig (mehrere) · 5 nur Formähnlichkeit (Vorschlag, nie
   automatisch Normteil) · 6 kein Treffer (keine Norm).
5. Messung aus Hüllquader oder mit Status Näherung erzeugt **nie** Stufe 1–3.
6. Gleiche Körper einer Baugruppe (heute eine Zeile) = Menge desselben Katalogartikels.
7. Ergebnis mit Zwischenspeicher, Schlüssel: Fingerabdruck v2 + Katalogstand + Matching-Version.

Zusätzliche Korrekturen der Namensauswertung (aus B01/B02, ohne Katalog, Paket P1a):
- „DIN EN 10219“, „DIN EN ISO …“: maßgeblich ist der **innerste** Nummernkreis (EN 10219, ISO 9013).
- Neue Liste **allgemeine Normen** (Toleranzen, Zeichnung, Schweißen, Oberflächen, Schneiden: ISO 2768, ISO 8015,
  ISO 1101, ISO 1302, ISO 128/129, ISO 2553, ISO 4063, ISO 5817, ISO 13920, ISO 9013, ISO 9606 …): machen nie ein
  Normteil, nur ein Hinweis in der Bezeichnung.
- Die Begriffe „DIN“, „ISO“ der Einstellung `step_normteile` zählen nur noch, wenn die Norm ein Verbindungselement ist
  (Vorgabeliste anpassen, Einstellung bleibt).

### 6.3 Normteil-Kandidaten im Prüfdialog

Wie Auftrag 6.9; Darstellung im Klassifizierungsfenster (3.1) als Tabelle Soll/Ist/Toleranz je Parameter, Treffergrund,
Katalogstatus und -stand, Alternativen. Formähnlichkeit erscheint nur als „Vorschlag“.

## 7. Datenquellen und Nutzungsrechte

| Quelle | Inhalt | Recht | Vorschlag |
|---|---|---|---|
| Eigene Zukaufartikel, EK-Preislisten | Norm, Größe, Artikelnummer | intern | sofort (Struktur, Artikelzuordnung) |
| Referenz-STEP aus eigenen bzw. von Kunden gelieferten Modellen | gemessene Parameter | Nutzung der Datei für die Kalkulation; Kopie im Katalog nur mit Patricks Freigabe | Hauptquelle für Maße („gemessen aus …“) |
| Normen (DIN Media/ISO), lizenziert | Maßtabellen | nur mit vorhandener Lizenz; Werte einzeln mit Norm-Ausgabe als Quelle | Patrick klärt (E5) |
| Herstellerkataloge (z. B. CAD-Portale von Lieferanten) | Modelle, Maße | Nutzungsbedingungen je Anbieter; Download nur von Hand außerhalb des Programms, Import als Datei | nur nach Prüfung |
| Eingabe von Hand | einzelne Werte | Quelle Pflichtfeld | immer möglich |

Das Programm lädt nichts aus dem Internet (Grundregel), der Katalog kommt nur über Eingabe oder Dateiimport.
Claude trägt **keine Normmaße aus dem Gedächtnis** ein. Testdaten verwenden eigens markierte Testfamilien
(„TEST-SECHSKANT“) mit erfundenen, als Test gekennzeichneten Maßen, damit keine Normwerte ohne Quelle im Repository
stehen.

## 8. Teststrategie, Referenzsammlung, Metriken

### 8.1 Bestehende Tests

Alle Tests aus Auftrag 2 bleiben mit ihren erwarteten Werten. Jeder Befund B01–B13 wird beim Beheben ein Testfall
(aus `werkzeuge/audit_step_erkennung.py`).

### 8.2 Neue Referenzsammlung (geplant: Ordner „klassen“ unter tests; gebaute Teile, keine Kundendaten)

| Gruppe | Fälle |
|---|---|
| Rohr/Profil | Rund/Quadrat/Rechteck/Oval, U/C/L/T, I/H, Voll, Flachstahl, Mehrkammer, Rohr mit Lasche/Kopfplatte/Flansch, Biegerohr, Knickrahmen, Gravur-Rohr (Regel), Sattelschnitt (Regel), Halfenschiene (Regel) |
| Blech/Kantteil | eben mit Innenkonturen, Winkel mit/ohne Radius, Hut/Z/U/C/Wanne/S, mehrachsig, Sicke, Rückkantung, Ausklinkung, Abwicklung fehlgeschlagen/teilweise |
| Drehteil | Welle, Stufenwelle, Drehbund mittig/am Ende, Bundbuchse, Buchse, Flansch mit Lochkreis, Ring, Einstich/Fase/Radius, Querbohrung, Schlüsselfläche, Gegenprobe Rohr mit Flansch |
| Frästeil | Fräsblock, Winkelblock, Platte mit Taschen, Bohrungen mehrere Richtungen, Hohlkörper, niedriger Füllgrad, Gegenproben Kantteil/Profil, Vierkant mit Bohrung (B12) |
| Normteil | Name + passende Form, `Part1` mit eindeutiger Testfamilie, falscher Name mit unpassender Form (B03), mehrere Kandidaten, knapp innerhalb/außerhalb Toleranz, Sondergeometrie ähnlich, Halbzeugnorm (B01), allgemeine Norm (B02), fehlender Eintrag, ersetzter Eintrag |
| Manuelle Korrektur | jede Klasse ↔ jede Klasse, Nachmessung, Näherung, nur dieses Teil / alle gleichen / markierte, wiederherstellen, zurücknehmen, Dialog schließen und öffnen, erneuter Import mit Lernregel, Geometrie unverändert (Netz-Prüfsumme gleich) |

Jede Datei hat eine Erwartung (Klasse, Unterart, Status, Katalog-ID) in einer JSON-Liste; Testdateien in `tests/alle.py`.

### 8.3 Metriken (geplantes Werkzeug „klassen_bericht“ unter werkzeuge)

Je Klasse und Unterart: Precision, Recall, falsch positive/negative, Verwechslungsmatrix, falsche Katalogzuordnung,
falsche Größe; aus der Prüfsammlung und der Tabelle `gelernt`: Korrekturquote und erneute Korrektur gelernter
Entscheidungen. Kantteile, Drehbunde, Frästeile, Normteile getrennt, keine Gesamtquote. Erst Ausgangsmessung (auf dem
heutigen Stand), dann Zielwerte mit Patrick (E7). Reale STEP-Dateien nur anonymisiert und mit Freigabe.

## 9. Umsetzungsplan

### 9.1 Pakete

| Paket | Inhalt | Befunde | Aufwand | Risiko | Schema / STEP-JSON |
|---|---|---|---|---|---|
| **P1a** Sofortkorrektur Normteil-Namen | Norm-Nummernkreis „DIN EN …“, Liste allgemeiner Normen, Vorgabeliste `step_normteile`, Tests | B01, B02 | klein (1 PR) | niedrig | – |
| **P1b** Klassifizierungsschicht | `_klasse` mit Ableitung Klasse/Unterart/Status aus Pool, Eingaben je Art, Verlauf, Rücknahme, Hüllquader-Kennzeichen, eine gemeinsame Wechselfunktion für Dialog und 3D, Schnappschuss in der Position | B05, B09, B11, B13 | mittel (2 PR) | mittel | – |
| **P1c** Nachmessung und Rückweg | `--nur-art/--koerper` im Messprogramm, Hintergrund-Nachmessung, Näherung, Normteil laut Name → Fertigung, Formprüfung vor dem Überspringen | B03, B04, B10 | mittel | mittel (Messprogramm) | – |
| **P1d** Bedienung | Spalte Art zweistufig, Klassifizierungsfenster, 3D-Legende, Vorher-Nachher-Bilder, Anleitung | – | mittel | niedrig | – |
| **P2a** Katalog | Schema 110, Pflegeoberfläche, Import/Export, Übernahme aus Zukaufartikeln, Teilen | – | groß (2 PR) | mittel (Schema) | Schema 110 |
| **P2b** Matching | Merkmale je Familie, Abgleich, Stufen, Prüfdialog, Position mit Katalog-ID/Stand, Cache | B06 | groß | mittel | – |
| **P3** Erkennungsqualität | Unterarten Dreh/Fräs/Kantteil, Status „mehrdeutig“, Klotz-Regel, Kandidaten im Messprogramm | B12 | mittel | **hoch** (Erkennungskern) | STEP-JSON 1.32 |
| **P4** Lernen v2 | Fingerabdruck v2, Tabelle `gelernt` je Kunde, Lernzentrale, Altbestand | B07, B08 | mittel | mittel | – |
| **P5** Abnahme | Referenzsammlung komplett, Bericht, Performance vorher/nachher, Anleitung und Katalogpflege-Anleitung | – | mittel | niedrig | – |

Reihenfolge: P1a → P1b → P1c → P1d → P2a → P2b → P4 → P3 → P5. P3 zuletzt, weil es den Erkennungskern ändert und
die Referenzsammlung braucht; P4 vor P3, damit die Lernschlüssel schon v2 sind. Jedes Paket ein eigener Draft-PR mit
Version main + 1.

### 9.2 Laufzeit

Kein Paket misst doppelt: Klassifizierung und Unterarten werden aus vorhandenen Kennwerten berechnet; Nachmessung nur
auf Anforderung je Körper; Formprüfung vor „Normteil laut Name“ nutzt die ohnehin gelesenen Flächen (gemessen wird
der Mehraufwand an der 870-Körper-Baugruppe, Ziel < 2 %). Katalogabgleich mit Vorfilter und Zwischenspeicher.

### 9.3 Risiken

- Erkennungskern (P3): Gefahr, bestehende Erwartungen zu verschieben → nur mit Referenzsammlung und Ausgangsmessung,
  Abweichungen einzeln Patrick vorlegen.
- Normteil-Formprüfung (P1c) verlängert die Messung großer Baugruppen leicht → messen, Schwelle mit Patrick.
- Lernen v2 (P4): alte Schlüssel sind nicht übertragbar → Altbestand bleibt lesbar, wird schrittweise ersetzt.
- Katalog (P2): ohne Maße kein geometrischer Treffer → Nutzen hängt an der Befüllung (E5).

### 9.4 Abstimmung mit laufenden Threads

- C-2026-002 (STEP-Härtung, #792–#796) und #790 ergänzen STEP-JSON 1.31 und ändern `step_geometrie.py`,
  `step_ergebnis.py`, `step_viewer.py`. P1a/P1b berühren diese Dateien nicht. P1c (Messprogramm-Option) und P3
  (STEP-JSON 1.32) starten erst, wenn #790 und #792–#796 gemergt sind.
- A-2026-006 (Anfrageerkennung, #791): keine gemeinsamen Dateien.

## 10. Entscheidungen für Patrick

| Nr. | Frage | Empfehlung |
|---|---|---|
| E1 | Klassifizierungsschicht über der heutigen Art (Kapitel 2) statt Umbau der Messart | ja |
| E2 | Normteil laut Name: vor dem Überspringen der Messung die Grundform prüfen; bei Widerspruch voll messen | ja (Regel 01.12. bleibt für passende Teile) |
| E3 | Formähnlichkeit (Sechskant, Kugel ohne Name) nur noch „Vorschlag“, außer ein eindeutiger Katalogtreffer | ja (B06); Kugel bleibt sicher, wenn Patrick das wünscht |
| E4 | Gelerntes standardmäßig je Kunde, global nur nach Freigabe in der Lernzentrale | ja |
| E5 | Katalog-Maße nur aus Referenz-STEP, lizenzierten Normen oder Eingabe mit Quelle; Patrick nennt die häufig genutzten Normteile bzw. bestätigt die Liste aus den Zukaufartikeln | ja |
| E6 | P1a (B01/B02) vorziehen als kleine Sofortkorrektur | ja |
| E7 | Zielwerte der Metriken erst nach der Ausgangsmessung festlegen | ja |
