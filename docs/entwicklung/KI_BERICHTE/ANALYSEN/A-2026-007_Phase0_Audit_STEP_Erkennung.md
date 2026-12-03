# ANALYSEBERICHT A-2026-007: STEP-Bauteilerkennung, manuelle Klassifizierung, Normteile (Phase 0)

| Feld | Inhalt |
|---|---|
| Auftragsnummer | A-2026-007 (Auftrag Patrick 03.12.2026, [Auftragsdatei](../../KI_AUFTRAEGE/CLAUDE/A-2026-007_STEP-Bauteilerkennung_und_Normteilkatalog.md)) |
| Bereich / Risikostufe | STEP-Messung, Art-Entscheidung, Norm-/Zukaufteile, Prüfdialog, Lernen, Übernahme / **hoch** (Erkennungskern, Schema) |
| Analysiert von / am | Claude / 03.12.2026 |
| Stand des Codes | `main` Commit `413e514` (Merge #781), Version 0.9.625, Schema 109, STEP-JSON 1.31 |
| Konzept (Teil 2) | [A-2026-007_Konzept_Klassifizierung_Normteilkatalog.md](../KONZEPTE/A-2026-007_Konzept_Klassifizierung_Normteilkatalog.md) |

**Nur Analyse.** Kein Programmcode geändert. Neu sind dieser Bericht, das Konzept, die Auftragsdatei und das
Prüfskript `werkzeuge/audit_step_erkennung.py`. Umsetzung erst nach Patricks Freigabe (Konzept Kapitel 10).

## 1. Lieferung „Vor der Implementierung“ (Auftrag Kapitel 15)

| Nr. | Lieferung | Wo |
|---|---|---|
| 1 | Geprüfter Commit | Abschnitt 2 |
| 2 | Datenflussdiagramm der STEP-Erkennung | Abschnitt 3 |
| 3 | Regeln, Messvarianten, Entscheidungspunkte | Abschnitt 4 |
| 4 | Fehlklassifizierungsfälle je Bauteilgruppe | Abschnitt 5 |
| 5 | Geometrieschlüssel und gelernte Korrekturen | Abschnitt 6 |
| 6 | Getrennte Modellierung Klasse / Unterart / Fertigung / Beschaffung | Konzept Kapitel 2 |
| 7 | Manuelle Auswahl, Nachmessung, Wiederherstellung, Historie | Konzept Kapitel 3 |
| 8 | Datenmodell und Startumfang Normteilkatalog | Konzept Kapitel 4 und 5 |
| 9 | Geometrie-/Maßmatching je Normteilfamilie | Konzept Kapitel 6 |
| 10 | Katalogdatenquellen und Nutzungsrechte | Konzept Kapitel 7 |
| 11 | Teststrategie, Referenzdatensatz, Metriken | Konzept Kapitel 8 |
| 12 | Umsetzungsplan mit Aufwand/Risiken und DB-Migration | Konzept Kapitel 9 und 10 |

## 2. Geprüfter Stand

- Der Auftrag nennt `e1a9c23` (Merge #776). Auf `main` liegen seitdem #779, #780, #781 (Anfrageverwaltung). Sie
  ändern **keine** der hier geprüften Dateien: `git diff e1a9c23 413e514 -- programm/step_messung
  programm/rohrlaser/{step,step_dialog,zukaufteile,importprofil,step_viewer,normteil}.py` ist leer. Die Befunde gelten
  für beide Stände.
- Offene PRs mit Berührung: #790 (Laserzeit nach Wanddicke: `step.py`, `step_geometrie.py`, `step_ergebnis.py`),
  #792–#796 (C-2026-002 STEP-Härtung: `step_geometrie.py`, `step_ergebnis.py`, `step_viewer.py`). Keiner ändert
  `step_arten.py`, `step_drehfraes.py`, `zukaufteile.py`, `importprofil.py` oder die Artwahl im Prüfdialog. Alle
  ergänzen STEP-JSON 1.31 nur um Felder („Version bleibt“). Abstimmung siehe Konzept Kapitel 9.4.
- Gelesen: `step_arten.py` (ganz), `step_drehfraes.py` (Schwellen, `pruefen`, Normteil-/Mutter-/Sechskantprüfung,
  Fingerabdruck), `step_geometrie.normteil_laut_name` und die Körperschleife, `step_messen` (Spalten, `_zeile`),
  `step_lesecache` (Schlüssel), `zukaufteile.py` (ganz), `importprofil.anwenden/normteil`, `normteil.py` (PART-004),
  `step.py` (Arten, Artwechsel, Lernen, Nachtrag von Hand, Normteil-/Dreh-/Blechposition), `step_dialog.py`
  (Spalte Art, Kontextmenü, Zukaufteile), `step_viewer.py` (Korrektur von Hand, `korrekturen_merken`),
  `art_korrekturen.py`, `lernen.py` (Lernzentrale), `bauteil_analyse.py` (Konfidenz), die Importkette in
  `angebot_fenster.py` (Zeilen 11260–11480), Einstellungen `stammdaten.py`/`step_einstellungen.py`.
- Nachweis: `python werkzeuge/audit_step_erkennung.py` baut jedes Teil selbst (OpenCascade wie
  `tests/formen_baukasten.py` bzw. Messwerte als dict) und ruft die **vorhandenen** Funktionen auf. Ergebnis auf
  `413e514`: **12 von 12 Befunden bestätigt**, dazu 12 Stichproben der Erkennung (Abschnitt 5.2). Jede Korrektur muss
  ihren Fall auf „nicht (mehr) nachweisbar“ bringen und wird dann Regressionstest in `tests/`.

## 3. Datenfluss (Ist)

```mermaid
flowchart TD
  A[STEP/IGES-Datei] --> B["STEP-Import.exe<br/>step_messen.zeilen / analysiere_datei"]
  B --> L["step_lesecache<br/>(SHA-256, LESER_STAND, OCP-Version)"]
  B --> K{"koerper_messen je Körper"}
  K -->|"Name nennt Norm/Lager<br/>und Hülle ≤ 150 mm"| N["normteil_laut_name<br/>nur Dreh-/Frästeil, kein Pool"]
  K -->|sonst| P["analysiere: Profil-/Rohrmessung<br/>+ step_drehfraes.pruefen"]
  P --> R["step_arten.entscheiden<br/>REGELN, erste Regel gewinnt"]
  R --> E["step_arten.ergaenzen<br/>Pool: alternative + arten{Gruppe} / arten_grund"]
  E --> NR["step_arten.nachregeln<br/>NACHREGELN + Mehrteilig-Markierung"]
  N --> Z["Zeile je Körper (SPALTEN)<br/>+ STEP-JSON 1.31 (step_ergebnis)"]
  NR --> Z
  Z --> I["Programm: angebot_fenster STEP-Import"]
  I --> IP["importprofil.anwenden<br/>Benennung, Normteil-Begriffe,<br/>zukaufteile.gelernt_anwenden + anwenden"]
  IP --> AG["step.arten_gelernt_anwenden<br/>(step_art_gelernt, global)"]
  AG --> PG["step.profile_gelernt_anwenden<br/>(je Kunde)"]
  PG --> D["STEP-Prüfdialog (step_dialog)<br/>Spalte Art, Kontextmenü Art, Zukaufteile …,<br/>Nachtragen von Hand, Aufteilen"]
  D <--> V["3D-Ansicht (step_viewer)<br/>art_setzen, korrekturen_merken"]
  D --> LM["OK: art_merken → step_art_gelernt<br/>zukaufteile.GELERNT, Prüfsammlung (art_korrekturen)"]
  D --> U["step.uebernehmen"]
  U --> U1["Rohr/Profil → Rohrlaserposition<br/>(Profilstammdaten, Rechner)"]
  U --> U2["Blech → _blech_position<br/>(Zukaufartikel Blech, Richtpreis)"]
  U --> U3["Rund-/Vierkantstahl → _voll_position"]
  U --> U4["Dreh-/Frästeil → _drehfraes_position<br/>(Zukauf, Richtpreis)"]
  U --> U5["Normteil → _normteil_position<br/>(zukauf_artikel Typ Normteil, normteil.merkmale)"]
```

Entscheidungsstellen und wo sie gespeichert werden:

| Stelle | Ergebnis | Gespeichert als |
|---|---|---|
| Messprogramm: Normteil laut Name | Dreh-/Frästeil, `art_regel` „Normteil“, kein Pool | Messwerte `art_grund` „Norm … im Bauteilnamen“ |
| Messprogramm: REGELN / NACHREGELN | Hauptart + Pool | Spalten `bauteiltyp`, `profilform`, `alternative`, `arten`, `art_grund`, `drehfraes` |
| Programm: Normteil-Begriffe | `_normteil` = Begriff (z. B. „DIN“) | nur im Speicher der Messwerte |
| Programm: Zukauf-Einordnung | `_zukaufteil` {kategorie, norm, groesse, grund, vertrauen} | Speicher; Entscheidung von Hand in `step_zukauf_gelernt` |
| Programm: gelernte Art | `art_setzen`, `_art_gelernt` | Einstellung `step_art_gelernt` {Schlüssel: [Gruppe, Datum]} |
| Prüfdialog / 3D: Art von Hand | `art_setzen`/`art_wechseln`/`von_hand`, `_art_gemessen`, `_original` | Speicher; beim OK gelernt (global) |
| Übernahme | Position je Art | Angebotsposition (Zukaufartikel-Verweis bzw. Rohrposition) |

Wichtig für das Konzept: Die **Klassifizierung existiert heute nur als Art der Messung** (drei Gruppen über
`bauteiltyp`/`profilform`) plus Merker mit Unterstrich im Speicher. Eine Unterart (Drehbund, Flansch, Kantteil-Form),
die Beschaffungsart und die Herkunft (automatisch / gelernt / von Hand) haben kein eigenes Feld; die Herkunft steht
nur als Text in `art_grund`. Nach dem Schließen des Dialogs bleibt davon nur die Position im Angebot.

## 4. Regeln, Messvarianten und Schwellen (Ist)

### 4.1 Art-Entscheidung im Messprogramm (`step_arten.py`)

| Reihenfolge | Regel | Voraussetzung | Wählt | Ausschlüsse / Gegenprobe |
|---|---|---|---|---|
| R1 | Biegerohr/Knickrahmen | Messung hat `biegerohr` oder `knick_schenkel` | Messung | keine; gewinnt vor jeder Dreh-/Frästeilprüfung |
| R2 | Kantteil | Dreh-/Frästeil erkannt **und** Kantteil mit Radien (`_kantteil`) | Messung | scharfkantige Abwicklung zählt nicht |
| R3 | Rohr mit Blech | Dreh-/Frästeil mit „Abflachung“ **und** `_rohr_blech` (Rohr ≥ 2 × Ø, Wand ≤ 0,3 × Ø, Anbau leichter als Rohr) | Messung | Bolzen mit kleiner Bohrung, Buchse mit Bund |
| R4 | Dreh-/Frästeil | `step_drehfraes.pruefen` fand ein Teil | Dreh-/Frästeil | – |
| R5 | Messung | sonst | Messung | – |
| N1 | Flachstahl → Blech | Flachstahl ohne Walzmaß mit Ausschnitten, oder kürzer als 3 × Breite | Blech aus Pool | Flachstahl in ganzen mm mit Bohrungen bleibt |
| N2 | Sonderprofil → Kantteil | Sonderprofil ohne Normprofil, Blech im Pool mit Radien bzw. abwickelbar bei unsicherer Wand | Blech | – |
| N3 | Winkel ohne Normmaß → Kantteil | L ohne Normprofil, kein ganzes mm, Wand < 0,075 × Schenkel, abwickelbar | Blech | dicke Zoll-Winkel bleiben L |
| N4 | Klotz → Frästeil | Quadrat-/Rechteckrohr, **Länge < Breite**, Wand unsicher | Dreh-/Frästeil aus Pool | – |
| M | Mehrteilig | Frästeil mit Füllgrad < 5 %, Kantteil mit ≥ 3 Schenkeln je Biegezone, Sechskant/Bolzen mit weiteren Teilen | gelb, nicht übernommen | nie automatisch zerlegt |

Schwellen in `step_drehfraes.py`: `DREH_ANTEIL` 0,85, `DREHFRAES_ANTEIL` 0,6, `FRAES_EBEN` 0,5, `FREI_MAX` 0,05,
`GEDRUNGEN` 3,0, `WAND_DICK` 0,2, `BUCHSE_WAND` 0,12, `WINKEL_TOL` 0,5°, `ACHS_TOL` 0,05 mm, `ANBAU_LAENGE` 1,5,
`BLOCK_DICKE` 20 mm, `SACK` 0,8, `NORMTEIL_FLAECHEN_MAX` 120, `SECHSKANT_TOL` 2 %, `MUTTER_HOEHE_MAX` 1,5 × SW.
In `step_arten.py`: `ROHR_BLECH_SCHLANK` 2,0, `ROHR_BLECH_WAND` 0,3, `WINKEL_DUENN` 0,075, `BOLZEN_SCHLANK` 2,0,
`MEHRTEILIG_FUELLGRAD` 0,05. Keine dieser Schwellen ist einzeln getestet dokumentiert; die Fälle stecken verteilt in
`test_art_auswahl`, `test_kantteile_vielfalt`, `test_step_kritisch`, `test_drehfraes`.

### 4.2 Messvarianten (Pool)

- Je Teil eine Hauptmessung, die nächstliegende Art in `alternative` (Flachstahl ↔ Blech, Profil ↔ Kantteil), die
  übrigen Gruppen in `arten` {Gruppe: Messwerte} oder mit Grund {Gruppe: {grund}}.
- Rohr/Profil wird im Pool **nie nachgemessen** („zu teuer“, `ergaenzen`): ist die Hauptart Blech oder
  Dreh-/Frästeil und hat die Profilmessung nichts geliefert, steht nur „von Hand nachtragen“.
- Dreh-/Frästeil im Pool kommt notfalls aus `fraesteil_von_hand` = **Hüllquader** mit Merkmal „von Hand gewählt“.
- Normteil laut Name: **kein Pool** (keine Blech-/Profilmessung), siehe B03/B04.

### 4.3 Normteil-/Zukaufteilerkennung im Programm (`zukaufteile.einordnen`, `importprofil.anwenden`)

Reihenfolge: (1) bekannte Norm eines Verbindungselements im Namen → sicher; (2) Lagerbezeichnung → sicher;
(3) Normteil an der Form (Kugel, Sechskant, Mutter) → **sicher**; (4) Begriff im Namen, klein und kein Rohr →
wahrscheinlich, sonst Vorschlag; (5) **irgendeine** andere Norm außer Halbzeugnorm → wahrscheinlich (Kategorie
„Normteil“); (6) nur Form (Scheibe, Stift, Hülse, Niet) → Vorschlag. Davor setzt die Begriffsliste der Einstellung
`step_normteile` (Vorgabe „ISO; DIN; Schraube; Mutter; Scheibe; Stift; Niet; Normteil“) `_normteil` auf den Begriff.
Größe kommt aus dem Namen, sonst aus der Messung. Eine **Norm wird nie erfunden** (gut), aber eine Norm aus dem Namen
wird **nie gegen die Geometrie geprüft** (B03).

## 5. Fehlklassifizierungsfälle

### 5.1 Bestätigte Befunde (`werkzeuge/audit_step_erkennung.py`)

| Nr. | Bereich | Befund | Ist (gemessen) | Schwere |
|---|---|---|---|---|
| B01 | Normteil | Halbzeugnorm in der Schreibweise **„DIN EN 10219“** (auch DIN EN 10305, DIN EN 10058) macht ein Rohr/Flachstahl zum Normteil | `halbzeug_norm` erkennt nur „EN 10219“; bei „DIN EN …“ zählt der Nummernkreis DIN. Begriff „DIN“ der Vorgabeliste → `_normteil='DIN'`. Rohr wird **nicht gelasert**, sondern Normteil-Zukauf | **hoch** |
| B02 | Normteil | Allgemeine Zeichnungsnormen im Namen (ISO 2768, DIN EN ISO 9013, ISO 13920) machen jedes Teil zum Normteil | `_normteil='ISO'`, „Norm … im Bauteilnamen (Kategorie nicht bekannt)“ | **hoch** |
| B03 | Normteil | Name „DIN 933 M8x20“ an einer Platte 100 × 50 × 5 | nicht gemessen, Frästeil aus Hüllquader, Merkmal „von Hand gewählt“ entfernt, kein Blech im Pool; Name ↔ Geometrie nie verglichen | hoch |
| B04 | Normteil | Normteil nur laut Name lässt sich im Prüfdialog nicht zum Fertigungsteil machen | `kann_fertigung` False, `ablehnen` ändert nichts; Artmenü sagt „mit dieser Messung nicht gemessen – STEP neu einlesen“ (falscher Grund) | hoch |
| B05 | Normteil | 3D-Ansicht „Rohr“ an so einem Normteil | `art_setzen` meldet False, hat aber `_normteil` entfernt und `_fertigung_hand` gesetzt; nächstes `anwenden` macht es still wieder zum Normteil | mittel |
| B06 | Normteil | Nur Form: Sechskant-Distanzstück SW 17 × 20, Bohrung Ø6,6 (kein Normteil) | automatisch **sicheres** Normteil „Mutter“ ohne Norm/Größe | mittel |
| B07 | Lernen | Geometrieschlüssel kollidiert: Platte 200 × 100 × 5 mit Bohrung an drei verschiedenen Stellen (eine davon gespiegelt) | dreimal `5\|100\|200\|9961\|7\|15`; auch der Zukauf-Lernschlüssel ist bei gleichem Namen („Body1“) gleich | hoch |
| B08 | Lernen | Gelernte Art/Zukauf-Entscheidung global für alle Kunden | Eintrag nur `[Gruppe, Datum]` bzw. `[Entscheidung, Kategorie, Datum]`: kein Kunde, Benutzer, Zähler, Quelle | mittel |
| B09 | Artwahl | Artwechsel Rohr/Profil → Blech → zurück | Werkstoff, Profil und Übernahme-Haken weg (nur Stückzahl bleibt); `_art_gemessen` zurückgesetzt, kein Verlauf | mittel |
| B10 | Artwahl | Gruppe ohne Messung (Dreh-/Frästeil „nicht messbar“) | nicht wählbar (ausgegraut), kein Nachmess- oder Näherungspfad | mittel |
| B11 | Artwahl | Nachregel „Klotz → Frästeil“ wählt eine Hüllquader-Näherung | Merkmal „von Hand gewählt“ wird gelöscht, Text nur „Frästeil“: Näherung sieht aus wie gemessen | mittel |
| B12 | Erkennung | Vierkant 40 × 40 × 60 mit Bohrung Ø20 | „Quadratrohr 40 × 10“; Klotz-Regel nur bei Länge < Breite | mittel |
| B13 | Anzeige | `bauteil_analyse` zeigt Konfidenz in % (95, 90, 85, 70 …) | feste Zahlen je Fall, nicht kalibriert (Auftrag 5.1: Prozent nur kalibriert) | niedrig |

B13 ist aus dem Code belegt (`bauteil_analyse.py` Zeilen 186–258), nicht im Skript.

### 5.2 Stichproben je Bauteilgruppe (Ist, ohne Name „Part1“)

| Teil | erkannt als | Grund / Unterart | andere Arten im Pool | Bewertung |
|---|---|---|---|---|
| Flansch Ø120 × 15, Bohrung Ø42, 4 × Ø11 auf LK 90 | Blech | – | Flachstahl, Frästeil | **mehrdeutig**: gelasert aus Blech plausibel, „Flansch“ als Unterart fehlt |
| Bundbuchse Bund Ø30 × 5, Schaft Ø20 × 25, Bohrung Ø12 | Drehteil | „2 Außendurchmesser (Absatz/Einstich)“ | Rundrohr | Klasse richtig, **Unterart Bundbuchse fehlt** |
| Stufenwelle Ø30/Ø20/Ø15 | Drehteil | „3 Außendurchmesser“ | Rundstahl | richtig, Unterart fehlt |
| Welle Ø25 × 80 mit Drehbund Ø50 × 10 | Drehteil | „2 Außendurchmesser“ | **offenes Sonderprofil** | Klasse richtig, Unterart Drehbund fehlt; Pool-Messung unsinnig |
| Ring Ø80/Ø60 × 10 | Blech | – | Flachstahl, Drehteil | mehrdeutig (Laser oder Drehen), Unterart Ring fehlt |
| Distanzhülse Ø20/Ø10,5 × 30 | Drehteil | „kurzes dickwandiges Rohr (Buchse?)“ | Rundrohr | richtig, Hülse nur als Zukauf-Vorschlag |
| Welle Ø20 × 100 mit Querbohrung Ø6 | Rundstahl | – | Drehteil | Regel „glatter Rundstahl bleibt Vollmaterial“; Querbohrung nur Zusatz |
| Fräsblock 80 × 60 × 40 mit Tasche | Frästeil | „Absatz/Tasche“ | U-Profil | richtig |
| Platte 100 × 100 × 30, Bohrungen 2 Richtungen | Frästeil | „Bohrungen aus mehreren Richtungen“ | Rechteckrohr, Blech | richtig |
| Winkelblock massiv, Wand 20 | Frästeil | „L-Profil ohne Normmaß mit dicker Wand“ | L-Profil | richtig |
| Rundrohr Ø60 × 3 × 400 mit Kopfplatte | Rundrohr | „Rohr mit angeschweißtem Blech (Kopfplatte)“ | Rundrohr, Drehteil | richtig (Regel L1) |
| Flachstahl 40 × 10 × 300 mit 2 Bohrungen | Flachstahl | – | Blech, Frästeil | richtig (Regel 20.10.2026) |

Folgerung: Die **Hauptgruppe** stimmt bei den gebauten Teilen meist; es fehlen die **Unterarten** (Bund, Flansch,
Ring, Buchse, Stufenwelle) und eine Kennzeichnung „mehrdeutig“. Die eigentlichen Fehlentscheidungen sitzen bei den
Normteilen (B01–B06), im Lernen (B07/B08) und in der Handkorrektur (B09–B11). Kantteile sind durch
`test_kantteile_vielfalt` (K1–K6) und `test_step_kantteile` breit abgedeckt; ein Kantteil mit fehlgeschlagener
Abwicklung bleibt heute schon ohne „sicher“ (Hinweis „Abwicklung prüfen“, `kant_gegenprobe`). Mehrachsige Kantteile
mit Sicken/Rückkantungen sind im Konzept als Testgruppe vorgesehen (Konzept 8.2), nicht als Befund.

### 5.3 Normteile laut Name werden nicht voll gemessen (Auftrag 3.6, P0 Punkt 4)

Gilt, wenn **alle** zutreffen: Einstellung `step_zukauf_begriffe` = ja (Vorgabe), der Bauteilname nennt eine Norm aus
`zukaufteile.NORMEN` oder eine Lagerbezeichnung, die Hülle ist höchstens 150 mm und die Dreh-/Frästeilprüfung liefert
ein Teil (sie liefert immer eins: notfalls den Hüllquader). Dann fehlen Blech-/Profilmessung, Pool, Konturen
(`sicherheit konturen = nicht ausgewertet`). Folgen: B03, B04, B05. Patricks Regel vom 01.12.2026 (sicher erkannte
Normteile nicht messen, wegen der Messzeit großer Baugruppen) bleibt im Konzept erhalten; neu ist nur eine schnelle
Formprüfung vor dem Überspringen und die gezielte Nachmessung, wenn Patrick ein solches Teil zum Fertigungsteil macht
(Konzept 3.3).

## 6. Geometrieschlüssel und gelernte Korrekturen (Auftrag 3.8, P0 Punkt 5)

| Lernquelle | Schlüssel | Geltung | Anzeige / Rücknahme |
|---|---|---|---|
| `step_art_gelernt` (Art) | Hülle auf 0,5 mm (sortiert), Volumen / 10, Flächen-, Kantenzahl | **global**, alle Kunden | Hinweis „Art wie am … von Hand gewählt“; Lernzentrale: vergessen |
| `step_zukauf_gelernt` (Zukauf/Fertigung) | Art-Schlüssel + Bauteilname | global | Grund „wie am … von Hand bestätigt“; Lernzentrale |
| `step_profil_gelernt` (Profil) | gemessenes Profil → gewähltes Profil | **je Kunde** | Lernzentrale |
| `step_rolle_gelernt` (Konturrolle, 3D) | Art-Schlüssel | global | – |
| Prüfsammlung (`art_korrekturen`) | Kennwerte ohne Namen | nur Sammlung für Regeln/Tests | Support-Paket |

Befunde: Der Art-Schlüssel ist lage- und drehunabhängig (gut), unterscheidet aber **nicht**, wo Bohrungen sitzen,
und nicht zwischen gespiegelten Teilen (B07). Typische Kollisionen: Links/Rechts-Teile, Laschen mit unterschiedlichem
Lochbild, gleich lange Rohre mit gleichem Konturvolumen. Weil `step_art_gelernt` global gilt (B08), überträgt eine
Korrektur bei Kunde A die Art auf ein anderes Teil von Kunde B, ohne dass es jemand merkt (der Hinweis nennt nur das
Datum). Das Zusatzarbeits-Lernen (`lernen.py`, Tabelle `gelernt`) zeigt das bessere Vorbild: je Kunde, Zähler,
Schwelle 3, sperren und vergessen. Der Fingerabdruck in `step_drehfraes.fingerabdruck` (Flächenzahl je Flächenart)
ist feiner, wird aber für das Lernen nicht benutzt. Vorschlag im Konzept Kapitel 3.6.

## 7. Manuelle Artwechsel und Datenverlust (P0 Punkt 6)

| Pfad | Was bleibt | Was verloren geht |
|---|---|---|
| Spalte Art / Kontextmenü Art (`art_setzen`) | Messung der alten Art im Pool, Stückzahl | `_uebernehmen`, `_profil`, `_werkstoff`, `_blech_artikel` (auch beim Zurückwechseln, B09) |
| Grenzfall Profil ↔ Kantteil (`art_wechseln`) | wie oben | wie oben |
| Nachtragen von Hand (`von_hand`) | Messung in `_original`, Rücknahme über „Nachtrag zurücknehmen“ | Konturen, wenn Länge ≠ Hüllmaß |
| 3D-Ansicht (`step_viewer.art_setzen`) | – | Zustand ändert sich auch bei Ergebnis False (B05) |
| Dialog neu aufbauen (`_baum_fuellen`) | Merker im Speicher | – (bleibt erhalten) |
| Erneuter Import derselben Datei | nur Gelerntes (Art global, Zukauf global, Profil je Kunde) | alle übrigen Handeingaben, Unterart gibt es nicht |

Es gibt keinen Änderungsverlauf je Teil, kein „letzte Änderung zurücknehmen“ und kein „automatische Erkennung
wiederherstellen“ außer dem Zurückwählen der gemessenen Art.

## 8. Ausgangsmessung der vorhandenen Tests

Gelaufen als Benutzer `nobody` mit `werkzeuge/mit_pg.py` (Container, siehe AGENTS.md Abschnitt 3):
`tests/alle.py -j 4 --nur test_art_auswahl test_kantteile_vielfalt test_step_kritisch test_step_bleche
test_drehfraes test_zukaufteile_step test_normteil_vorab test_normteil_lernen test_step_referenz test_step_kantteile`.

Ergebnis: **10 Tests grün** (`test_art_auswahl`, `test_kantteile_vielfalt`, `test_step_kritisch`,
`test_step_bleche`, `test_drehfraes`, `test_drehfraes_preis`, `test_zukaufteile_step`, `test_normteil_vorab`,
`test_normteil_lernen`, `test_step_kantteile`; 156 s mit 4 Prozessen). `test_step_referenz` steht in `EIGEN` (eigener
Workflow) und lief einzeln: grün, 58/58 Fälle, 567/567 Merkmale. Das ist die Ausgangslage für P1–P5; die Befunde B01–B13
sind von diesen Tests **nicht** abgedeckt. Kein Test wurde geändert. `ruff check werkzeuge/audit_step_erkennung.py`:
ohne Befund.

## 9. Zusammenfassung

1. Die Mehrfachmessung (Pool je Gruppe) und die Regelliste sind eine tragfähige Grundlage; ein zweites
   Erkennungssystem ist nicht nötig.
2. Die größten Risiken liegen bei den Normteilen: Halbzeug- und Zeichnungsnormen werden zu Normteilen (B01, B02), ein
   Name wird nie gegen die Geometrie geprüft (B03) und der Rückweg zum Fertigungsteil fehlt (B04, B05). B01/B02
   betreffen schon heute echte Angebote (Rohr wird nicht kalkuliert) und sollten als Sofortkorrektur vorgezogen werden
   (Konzept 10, Paket P1a).
3. Das Lernen ist zu grob (B07, B08) und überträgt Korrekturen global.
4. Die Handkorrektur verliert Eingaben, kennt keine Unterart, keinen Nachmesspfad und keinen Verlauf (B09–B11).
5. Unterarten (Drehbund, Bundbuchse, Flansch, Ring, Stufenwelle, Kantteil-Form, Fräsblock) fehlen als Feld; die
   Messung kennt die nötigen Kennwerte (Außendurchmesser-Liste, Bohrungen, Taschen) aber schon.
