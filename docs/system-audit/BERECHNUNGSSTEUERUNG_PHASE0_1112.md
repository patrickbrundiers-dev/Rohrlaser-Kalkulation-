# C-2026-009 Intelligente Berechnungssteuerung – Phase 0 (Bestandsaufnahme)

Stand 11.12.2026, gemessen auf `main` e118a42 (Version 0.9.691, vor #875/#876), Linux-Testumgebung mit 4 Kernen,
PostgreSQL 16, Python 3.12. **In Phase 0 wurde keine Berechnungslogik verändert.** Neu ist nur das
Messwerkzeug `werkzeuge/berechnungs_landkarte.py` und dieser Bericht.

## 1. Methode

* **Rechenkern-Baseline:** `werkzeuge/rechen_benchmark.py lauf` (Testangebote S/M/L/XL aus
  `tests/testangebote_gross.py`, je 3 Wiederholungen, allein auf dem Rechner, ohne Profiler).
* **Berechnungslandkarte:** `werkzeuge/berechnungs_landkarte.py` öffnet ein Angebot in der echten
  Angebotsseite (Qt offscreen) und spielt 18 Bedienschritte nach (Öffnen, Neu laden, Reiterwechsel,
  Zellen ändern, Kopf ändern, Materialpreis ändern, Optimieren, Maschinenvergleich, Staffelpreise,
  Angebots-PDF zweimal, Werkstatt-PDF, Kalkulations-PDF). Je Schritt zählt es rund 75 Rechenstufen
  (Kalkulation, Optimierung, Schnittzeiten, Positionswerte, Maschinenvergleich, Staffeln, Check,
  3D-Netze, Datenbank-Kontext …) mit Aufrufer, Faden und einer Prüfsumme der Eingaben. Damit sieht man,
  welche Rechnung **mit schon einmal gerechneten Eingaben** erneut läuft. Das Werkzeug wartet nach jedem
  Schritt, bis alle Hintergrundrechnungen fertig sind (Ruhe), und vermerkt, welche Kopf-, Positions- und
  Stammdatenfelder sich durch den Schritt geändert haben.
* **Protokolle** enthalten nur Funktionsnamen, Zähler, Zeiten und Prüfsummen, keine Kundendaten oder
  Geometrie.
* **Angebote:** Testangebote S (5 Pos.), M (50), L (200) und ein echtes Angebot aus 38 Positionen
  (38 STEP-Dateien aus dem Supportpaket vom 18.11., per STEP-Import angelegt).
* Rohdaten der Zeiten: `docs/system-audit/messung_2026-12-11_berechnung/`.
* Zählungen stammen aus Läufen mit Zählern, Zeiten aus Läufen mit `--ohne-zaehler` (3 Wiederholungen,
  Median).

## 2. Rechenkern-Baseline (Sekunden, Median / p95 aus 3 Läufen)

| Messung | S | M | L | XL |
|---|---|---|---|---|
| Optimieren kalt | 0,005 / 0,027 | 0,045 / 0,060 | 0,553 / 0,621 | 6,641 / 6,714 |
| Optimieren warm | – | – | – | 0,235 |
| Kalkulation kalt | 0,014 | 0,094 | 0,377 | 0,902 |
| Kalkulation warm (Merker) | – | 0,009 | 0,035 | 0,097 |
| Staffeln kalt | 0,124 | 0,387 | 1,195 | – |
| Maschinenvergleich kalt | 0,057 | 0,394 | 2,151 | – |

Speicher bis 140 MB. Fingerabdrücke der Ergebnisse sind in `messung_2026-12-11_berechnung/rechenkern_baseline.json` festgehalten
(z. B. Kalkulation M c56e6451a8e36d5a, Optimieren XL f24c742c2a5a80b7); jede spätere Phase muss
dieselben Abdrücke liefern.

## 3. Bedien-Baseline (Sekunden, Median aus 3 Durchgängen, ohne Zähler)

| Schritt (bedienbar / Hintergrund fertig) | S | M | L | STEP (38 Pos.) |
|---|---|---|---|---|
| Angebot öffnen | 1,28 / 1,29¹ | 4,55 / 4,56¹ | 15,20 / 15,21¹ | 0,00 / 0,02 |
| Neu laden unverändert | 0,17 / 0,18 | 0,43 / 0,46 | 1,35 / 1,41 | 0,85 / 0,86 |
| Reiterwechsel 3× (Hauptreiter) | 0,25 / 0,26 | 0,45 / 0,47 | 0,35 / 0,36 | 0,34 / 0,35 |
| Unterreiter durchklicken | 0,27 / 0,27 | 0,56 / 0,56 | 0,69 / 0,70 | 1,22 / 1,22 |
| Zelle Bezeichnung ändern | 0,22 / 2,07¹ | 0,43 / 3,33¹ | 1,14 / 7,93¹ | 0,96 / 3,62¹ |
| Zelle Stückzahl ändern | 0,22 / 1,99 | 0,55 / 3,65 | 1,57 / 10,04 | 0,97 / 4,15 |
| Zelle Länge ändern | 0,23 / 1,95 | 0,64 / 4,32 | 1,78 / 10,01 | 1,05 / 4,07 |
| Kopf Angebotsaufschlag ändern | 0,20 / 2,11¹ | 0,55 / 3,21¹ | 1,66 / 8,40¹ | 1,53 / 4,49¹ |
| Materialpreis (Stammdaten) ändern | 0,79 / 2,62 | 1,12 / 3,78 | 2,28 / 8,62 | 1,52 / 4,19 |
| Optimieren (Knopf) | 0,21 / 1,35 | 0,61 / 1,88 | 2,25 / 2,25 | 1,42 / 4,08 |
| Maschinenvergleich (Knopf) | 0,04 / 0,04 | 0,05 / 0,06 | 2,13 / 2,14 | 0,05 / 0,06 |
| Staffelpreise rechnen | 0,42 / 0,43 | 1,99 / 1,99 | 7,38 / 7,39 | 0,12 / 0,14 |
| Angebots-PDF | 0,49 / 1,62 | 1,68 / 2,93 | 3,20 / 3,54 | 2,95 / 6,51 |
| Angebots-PDF zweimal | 0,16 / 0,16 | 0,39 / 0,41 | 1,73 / 1,75 | 1,23 / 1,25 |
| Werkstatt-PDF | 0,11 / 0,12 | 0,77 / 0,78 | 2,40 / 2,41 | 2,51 / 2,52 |
| Kalkulation-PDF | 0,14 / 0,15 | 0,67 / 0,68 | 2,60 / 2,61 | 2,85 / 2,85 |
| Neu laden unverändert (Ende) | 0,19 / 1,35 | 0,53 / 1,91 | 1,72 / 1,73 | 2,02 / 5,36 |

¹ nur erster Durchgang: die Wiederholungen setzen denselben Wert, dann gibt es nichts zu rechnen.
Angebot öffnen wird nur im ersten Durchgang gemessen; beim STEP-Angebot ist es schon durch den Import offen.
STEP-Import der 38 Dateien bis Ruhe: 676 s (davon der Großteil STEP-Messung, nicht Teil dieses Auftrags).
Die zweite Zahl ist die Zeit, bis alle Hintergrundrechnungen fertig sind (Wartezeit von 1,6 s Ruhe-Erkennung abgezogen).

Auffällig: bei L dauert jede Zelländerung 8–10 s bis Ruhe (Staffeln im Hintergrund), beim echten Angebot
mit 38 Positionen 4 s (Maschinenvergleich im Hintergrund), das Angebots-PDF 6,5 s.

## 4. Berechnungslandkarte – wer rechnet was, wann

```
Bedienschritt (Zelle, Kopf, Preis, Knopf)
  └─ AngebotSeite.neu_laden ─ _neu_laden
       ├─ PositionenModell.rechnen ─ position_werte (je Position) ─ Schnittzeiten ─ dynamik.folge / ende_abfall
       ├─ _ergebnisse_anzeigen ─ _rechnung ─ rechnen.kalkulation (Merker 600 s) ─ _kalkulation_messen ─ optimieren
       ├─ freigabe_punkte (Check, 1 s nach Ruhe)
       ├─ _maschinen_punkt ─ Hintergrund: maschinen_vergleich ─ je Maschine optimieren + kalkulation (≤ 80 Pos.)
       └─ Staffelseite.planen ─ Hintergrund: staffeln.rechnen_alle ─ je Stufe kalkulation
Angebots-PDF
  └─ angebot_daten ─ staffelpreise_aktuell ─ (Staffeln neu, falls veraltet)
     └─ preise_festschreiben ─ neu_laden (wenn Preisbasis anders) ─ alles oben nochmal
Kalkulations-PDF ─ bearbeitung.py:154 ─ _schneidzeit_teile (ohne Merker)
```

### Zählung je Bedienschritt (Angebot M, 50 Positionen)

| Schritt | Neu laden | Kalkulationen (echt) | Optimierungen | Schnittzeiten | Positionswerte | Masch.-Vergl. | Staffelläufe |
|---|---|---|---|---|---|---|---|
| Neu laden unverändert | 1 | 7 (7) | 6 | 54 | 700 | 0 | 1 |
| Zelle Bezeichnung | 1 | 7 (7) | 6 | 55 | 700 | 0 | 1 |
| Zelle Stückzahl | 1 | 7 (7) | 6 | 104 | 700 | 0 | 1 |
| Kopf Angebotsaufschlag | 1 | 8 (8) | 6 | 154 | 750 | 0 | 1 |
| Optimieren (Knopf) | 1 | 4 (3) | 4 | 200 | 200 | 1 (3 Maschinen) | 0 |
| Angebots-PDF | 1 | 13 (11) | 12 | 354 | 900 | 2 (6) | 2 |
| Angebots-PDF zweites Mal | 0 | 4 (3) | 3 | 150 | 150 | 1 (3) | 2 |
| Kalkulations-PDF | 0 | 0 | 0 | 50 | 50 | 0 | 0 |

Die meisten Kalkulationen je Änderung kommen aus dem Staffel-Hintergrundlauf (eine je Stufe).

### Echtes Angebot (38 Positionen aus STEP)

| Schritt | Neu laden | Kalkulationen (echt) | Optimierungen | Schnittzeiten | Masch.-Vergl. |
|---|---|---|---|---|---|
| STEP-Import | 3 | 6 (5) | 4 | 137 | 1 (3) |
| Neu laden unverändert | 1 | 4 (3) | 3 | 0 | 1 (3) |
| Reiterwechsel 3× | 0 | 0 | 0 | 0 | 0 |
| Zelle Bezeichnung | 1 | 4 (3) | 3 | 4 | 1 (3) |
| Zelle Stückzahl | 2 | 8 (8) | 7 | 8 | 2 (6) |
| Kopf Angebotsaufschlag | 1 | 5 (4) | 3 | 137 | 1 (3) |
| Angebots-PDF | 1 | 5 (4) | 3 | 137 | 1 (3) |
| Kalkulations-PDF | 0 | 1 (0) | 0 | 33 (alle schon gerechnet) | 0 |
| Neu laden (Ende) | 1 | 4 (4) | 3 | 137 | 1 (3) |

## 5. Befunde (priorisiert)

| Nr. | Befund | Beleg | Wirkung | Vorschlag |
|---|---|---|---|---|
| B-01 | **Maschinenvergleich rechnet nach jeder Änderung im Hintergrund neu** (bis 80 Positionen). Sein Merker-Schlüssel ist der ganze Angebotskopf ohne 5 Felder, also auch nach Versand-, Preisbasis- oder Staffelpreis-Änderung, die das Ergebnis nicht berühren. | STEP: nach jedem Schritt (auch unverändertem Neuladen, Bezeichnung, PDF) 3 Maschinenläufe, je Lauf Optimierung + Kalkulation + Schnittzeiten aller Positionen. | größter Hintergrund-Leerlauf bei normalen Angeboten | Automatik aus macht der Rahmengenerator-Thread; hier: Schlüssel nur aus nachweislich gelesenen Feldern (Phase 2). |
| B-02 | **Schnittzeit-Merker zu grob:** Schlüssel enthält Kopffelder, die die Schnittzeit nicht liest (`staffelpreise`, `versand`, `preisbasis`, `angebotsaufschlag` …). | STEP: Aufschlag ändern, PDF und Neu laden (Ende) rechnen alle 137 Schnittzeiten neu; M: `dynamik.folge` 1572 von 1733 Läufen mit schon gerechneten Eingaben. | alle Schnittzeiten nach jedem Speichern von Staffelpreisen/PDF | Schlüssel per Zugriffs-Spur (`tests/test_rechenkern_2411.py` Spur) auf gelesene Felder begrenzen, bitgleich. |
| B-03 | **Angebots-PDF rechnet das Angebot erneut durch:** `preise_festschreiben` ruft `neu_laden`, danach laufen Kalkulation, Maschinenvergleich und Staffeln nochmals. | M: 13 Kalkulationen (11 echt), 12 Optimierungen, 354 Schnittzeiten, 2 Maschinenvergleiche je PDF-Klick. | spürbare Wartezeit beim PDF | Festschreiben ohne Neurechnung, wenn sich die Preisbasis nicht ändert (Nachweis gleicher Preise). |
| B-04 | **Kein „nur einmal gleichzeitig“ (Single-Flight):** Staffel-Hintergrund und PDF-Vordergrund rechnen denselben Stand parallel; `rechenmerker.Merker.holen` rechnet außerhalb der Sperre. | L, zweites PDF: Kalkulation 5× und Optimierung 4× doppelt gleichzeitig. | doppelte CPU-Last gerade bei großen Angeboten | Single-Flight im Merker: zweiter Aufrufer wartet auf das Ergebnis des ersten. |
| B-05 | **Kalkulations-PDF rechnet alle Schnittzeiten neu** (`bearbeitung.py:154` außerhalb des Merkers, am Dauermerker vorbei). | STEP: 33 von 33 identisch schon gerechnet. | 0,5 s+ je Kalkulations-PDF | Weg über den vorhandenen Merker leiten, bitgleich. |
| B-06 | **Stand-/Eingabekennung mehrfach je Schritt** (`stand_optimierung`, `eingabe_kennung`). | PDF 14–20×, STEP-Import 41×, Kalkulations-PDF 6× (5 gleich). | klein je Aufruf, viele Aufrufe | je Schritt einmal merken. |
| B-07 | **3D-Vorschaubilder aller Positionen beim Öffnen** (`rohr3d.netz` über `PositionenModell.vorschau`, auch für nicht sichtbare Zeilen, weil die Spaltenbreite alle Zeilen abfragt). | M: 50 Netze beim Öffnen. | Öffnen langsamer | nur sichtbare Zeilen, Rest bei Bedarf. |
| B-08 | **Positions- und Stangenwerte nur je Lauf gemerkt:** jeder Staffellauf rechnet dieselben Inhalte neu. | M: `_position_werte` 4004 von 6100 schon gerechnet, `_stangen_werte` 114 von 177. | Hauptanteil der Staffel-Hintergrundzeit | gemeinsam mit Staffel-Thread (C-2026-010): Inhaltsschlüssel statt Laufkennung. |
| B-09 | **Jede Zelländerung lädt das ganze Angebot neu** (alle Positionen + ganze Kalkulation), keine positionsweise Ungültigkeit. | jede Zeile Tabelle 4: 1 Neu laden. | wächst mit Angebotsgröße | Kern von Phase 2/5, erst nach den Merker-Phasen. |
| B-10 | **STEP-Import lädt dreimal neu** (bekannt als D4 aus STABILITAET_1811). | STEP-Import: 3 Neu laden, 1 Maschinenvergleich. | Import-Ende | zusammenfassen auf ein Neu laden. |

### Geprüft ohne Befund

* **„3 identische Kalkulationen“ (STABILITAET_1811):** heute behoben (#567). Keine echte Kalkulation lief mit
  schon gerechneten Eingaben (M: 72 echte, STEP: 47 echte, 0 Wiederholungen).
* **Reiterwechsel ohne Änderung** rechnet nichts (STEP: 0). Bei M/L einmal Neu laden, nur weil vorher
  Staffelpreise gespeichert wurden.
* **Stammdaten-Zwischenspeicher** wird nur beim Öffnen und bei echter Preisänderung neu gebaut.
* **Einstellungen** werden während der Bedienschritte nicht geschrieben.
* **Materialpreis → Neuoptimierung** ist fachlich richtig (Lieferlängenwahl nach €/m).
* **Bezeichnung ist rechenrelevant** (Kundenregeln `zusatz_regeln.py`, Artikel-Gravur) – die Neuberechnung
  nach Bezeichnungsänderung ist also nicht überflüssig.
* L (200 Pos.): Maschinenvergleich läuft nicht im Hintergrund (über 80 Positionen).

## 6. Abgrenzung zu anderen Aufträgen

* **Staffelpfad** (`staffeln.py`, `staffel_seite.py`, dreifaches `rechnen_alle` im PDF) → C-2026-010
  „Staffelberechnung 2.0“. Hier nur der gemeinsame Merker (B-08) in Absprache.
* **Maschinenvergleich-Automatik standardmäßig aus** → Rahmengenerator-2.0-Auftrag. Hier nur Schlüssel und
  Single-Flight.
* **PDF-Status/Versandeintrag** → Auftrag Angebots-/Kalkulations-PDF. Hier nur das Neu-Rechnen beim
  Festschreiben (B-03).
* Geometrie/Messkern → Algorithmus 2.0.
* Hinweis aus dem PDF-Auftrag: `rechnen.zeitbasis_aus` schreibt dort künftig zusätzlich `maschine["rechenweg"]`
  (nur Anzeige). Das ändert einmalig den Schlüssel in `maschinen_vergleich.schluessel`; der neue Schlüssel in
  Phase 2 muss dieses Anzeigefeld ausnehmen.

## 7. Vorschlag Phasen 1–8

| Phase | Inhalt | Befunde | Risiko |
|---|---|---|---|
| 1 | Single-Flight im Merker, Stand-/Eingabekennung je Schritt einmal, Kalkulations-PDF über Merker | B-04, B-05, B-06 | gering, bitgleich |
| 2 | Abhängigkeitsmatrix per Zugriffs-Spur; Schlüssel von Schnittzeit und Maschinenvergleich nur aus gelesenen Feldern | B-01, B-02 | mittel, Nachweis per Spur + Fingerabdruck |
| 3 | Angebots-PDF: Festschreiben ohne Neurechnung bei gleicher Preisbasis | B-03 | mittel, Vorher/Nachher-Preise |
| 4 | 3D-Vorschau nur sichtbare Zeilen; STEP-Import einmal neu laden | B-07, B-10 | gering |
| 5 | Positions-/Stangenwerte mit Inhaltsschlüssel (mit Staffel-Thread) | B-08 | mittel |
| 6 | Positionsweise Neuberechnung bei Zelländerung | B-09 | hoch, eigener Plan vor Umsetzung |
| 7 | Diagnose: Zähler je Bedienschritt im Programm (Hauptadmin → Diagnose) | – | gering |
| 8 | Landkarte als Regressionstest mit Zählgrenzen je Schritt + Abschlussmessung | alle | gering |

Für jede Phase gilt: gleiche Fingerabdrücke wie in Abschnitt 2, Vorher/Nachher-Zeiten mit diesem Werkzeug,
keine Änderung an Formeln, Toleranzen, Rundungen oder Preislogik.

## 8. Werkzeug

```
werkzeuge/testumgebung.sh test werkzeuge/berechnungs_landkarte.py AUSGABE.json --groesse M
werkzeuge/testumgebung.sh test werkzeuge/berechnungs_landkarte.py AUSGABE.json --step ORDNER
  --ohne-zaehler   nur Zeiten (für Vorher/Nachher)
  --wdh N          Bedienschritte N-mal wiederholen
```

## 9. Ergebnis Phasen 1–8 (umgesetzt 11.12.2026, Freigabe Patrick 17:43 UTC)

Alle Änderungen sind reine Wiederverwendung schon gerechneter Ergebnisse: keine Formel, Toleranz, Rundung,
Geometrie oder Preislogik wurde verändert, kein Prüfschritt übersprungen. Jeder Schlüssel enthält alle gelesenen
Eingaben (Nachweis per Zugriffs-Spur in `tests/test_berechnungssteuerung_1112.py`), alle Merker sind in Größe und
Lebensdauer begrenzt.

| Phase | Umsetzung | Befund |
|---|---|---|
| 1 | `rechenmerker.Merker`: nur einmal gleichzeitig (zweiter Faden mit denselben Eingaben wartet auf das Ergebnis des ersten, höchstens 120 s; scheitert die Rechnung, rechnet er selbst; ein Faden, der selbst gerade rechnet, wartet nie – kein Verklemmen). `rechnen.eingabe_kennung` gemerkt (32 Einträge, 600 s). Kalkulations-PDF, Angebotsakte und `bearbeitung.fuer_position` rechnen Schnittzeiten über den Merker. | B-04, B-05, B-06 |
| 2 | Schnittzeit-Schlüssel ohne Kopffelder, die die Schnittzeit nachweislich nicht liest (`KOPF_OHNE_SCHNITTZEIT`: Staffelpreise, Versand, Preisbasis, Aufschlag, Rabatt, Skonto, Texte …); Maschinenvergleich-Schlüssel zusätzlich ohne Staffelpreise, Versand, Vorgang, Optimierungszeitpunkte. | B-01, B-02 |
| 3 | Kalkulations-Merker ohne die Felder, die das Festschreiben beim Angebots-PDF schreibt (`KOPF_OHNE_KALKULATION`: VK-Snapshot, Staffelpreise, Versand, Vorgang, Zeitpunkte, Preisbasis-Snapshot). Danach trifft das Neu laden nach dem PDF den Merker, statt neu zu rechnen. | B-03 |
| 4 | Geprüft, keine Änderung: STEP-Import lädt dreimal, weil drei verschiedene Stände entstehen (leeres Angebot, importierte Positionen, automatisch optimiert) – nötig. 3D-Vorschaubilder entstehen nur beim ersten Öffnen über die Spaltenbreite (`spaltenbreite.PRUEF_ZEILEN`), danach gemerkt; das gehört zum Auftrag Angebotsspalten. | B-07, B-10 |
| 5 | Positionswerte über die Rechenläufe nach Inhalt gemerkt (`KOPF_OHNE_POSITIONSWERTE`, 4000 Einträge, 600 s, nur innerhalb `rechnen.merker()`), ohne tiefe Kopie (eine Kopie kopierte ganze Stammdatentabellen und kostete +30–90 %). Staffeln S/M/L: 90→71, 900→656, 3600→2606 Positionsrechnungen, Zahl für Zahl gleich. | B-08 |
| 6 | Plan statt Umbau: Positionsweise Neuberechnung ist mit Phase 2 und 5 faktisch erreicht – nach einer Zelländerung werden nur die Schnittzeiten und Positionswerte der geänderten Position neu gerechnet (M: 5 statt 104 Schnittzeiten), der Rest kommt aus den Inhalts-Merkern. Optimierung und Kalkulation sind von Natur aus angebotsweit (Stangenbelegung, Summen). Ein Teil-Neuladen der Oberfläche bringt nach dieser Messung zu wenig für das Risiko und wird nicht empfohlen. | B-09 |
| 7 | Diagnose (Hauptadmin → Diagnose, `diagnose.txt` im Supportpaket): neuer Abschnitt „Rechnungen je Bedienschritt“ für die letzten 20 Schritte (Angebot neu laden, Optimieren, STEP-Import, Angebots-/Werkstatt-/Kalkulations-PDF) mit Anzahl, Zeit und Doppelrechnungen; nur Funktionsnamen, Zähler, Zeiten. | – |
| 8 | `tests/test_berechnungslandkarte_1112.py`: Landkarte auf Angebot S mit Zählgrenzen (Kalkulations-PDF 0 Schnittzeiten, zweites PDF und Neu laden 0 Maschinenvergleiche/Kalkulationen, Aufschlag/Materialpreis 0 Schnittzeiten, Zelle nur die geänderte Position, im ganzen Lauf keine Wiederholung mit schon gerechneten Eingaben). | alle |

### Rechenkern: gleich

`werkzeuge/rechen_benchmark.py` S/M/L/XL vor/nach: **alle 30 Fingerabdrücke gleich**. Die Zeiten des reinen
Rechenkerns ändern sich nicht nennenswert (Einzelläufe streuen ±20 %; Staffeln kalt L mit 5 Läufen 1,24 s → 1,31 s
unter Last, im Profil 1,82 s → 1,75 s, Positionswerte 0,50 s → 0,35 s). Gewonnen wird nicht im Kern, sondern
durch weggefallene Wiederholungen bei der Bedienung.

### Bedienung vorher/nachher (Sekunden, Median aus 3 Durchgängen, „bis Ruhe“ = bis Hintergrund fertig)

| Schritt | M vorher | M nachher | L vorher | L nachher |
|---|---:|---:|---:|---:|
| Zelle Stückzahl ändern, bis Ruhe | 3,94 | 2,45 | 10,00 | 3,77 |
| Zelle Länge ändern, bis Ruhe | 4,40 | 2,35 | 11,67 | 3,90 |
| Materialpreis ändern, bis Ruhe | 4,02 | 2,68 | 9,18 | 3,96 |
| Kopf-Aufschlag ändern, bis bedienbar | 0,61 | 0,38 | 1,80 | 1,18 |
| Staffelpreise rechnen | 2,17 | 0,52 | 7,27 | 1,61 |
| Angebots-PDF, bis bedienbar | 1,85 | 1,01 | 3,34 | 3,07 |
| Angebots-PDF, bis Ruhe | 3,33 | 2,34 | 3,64 | 3,62 |
| Kalkulations-PDF | 0,66 | 0,72 | 2,73 | 2,54 |
| Neu laden unverändert (Ende), bis Ruhe | 2,03 | 0,47 | 2,15 | 1,21 |
| Angebot öffnen | 4,68 | 4,73 | 15,88 | 15,90 |

Echtes Angebot (38 Positionen aus den STEP-Dateien des Supportpakets 18.11., Ruhe = bis 1,6 s nichts mehr läuft):

| Schritt | vorher | nachher |
|---|---:|---:|
| Angebots-PDF, bis bedienbar | 2,63 | 1,83 |
| Angebots-PDF, bis Ruhe | 7,68 | 6,40 |
| Angebots-PDF zweimal, bis bedienbar | 1,17 | 0,39 |
| Werkstatt-PDF | 2,15 | 1,36 |
| Kalkulations-PDF | 2,76 | 1,49 |
| Neu laden unverändert (Ende), bis Ruhe | 6,54 | 2,41 |
| Zelle Stückzahl ändern, bis Ruhe | 6,17 | 5,23 |
| Zelle Länge ändern, bis Ruhe | 6,06 | 5,45 |
| Materialpreis ändern, bis Ruhe | 5,85 | 5,51 |
| STEP-Import bis Ruhe (Messung dominiert) | 698 | 669 |

Unverändert (im Rahmen der Streuung): Öffnen, Reiterwechsel, Optimieren, Werkstatt-PDF. Während der M-Messung
lief eine Profilmessung parallel; kleine Abweichungen dort (Werkstatt-PDF 0,75 → 0,90 s) sind Streuung, bei L
gleich.

### Zählung je Bedienschritt (Angebot M, Landkarte mit Zählern)

| Schritt | Schnittzeiten | Positionswerte | Kalkulationen | Maschinenvergleich (Maschinen) |
|---|---|---|---|---|
| Zelle Stückzahl / Länge | 104 → 5 | 650 → 357 | 7 → 7 (Daten geändert, je Staffelstufe eine) | 0 → 0 |
| Materialpreis ändern | 104 → 0 | 650 → 406 | 7 → 7 | 0 → 0 |
| Kopf Angebotsaufschlag | 154 → 0 | 700 → 406 | 8 → 7 | 0 → 0 |
| Angebots-PDF | 354 → 254 | 850 → 506 | 11 → 9 | 2 (6) → 1 (3) |
| Angebots-PDF zweites Mal | 150 → 0 | 150 → 0 | 4 → 0 | 1 (3) → 0 |
| Kalkulations-PDF | 50 → 0 | 50 → 0 | 0 → 0 | 0 → 0 |
| Neu laden unverändert (Ende) | 200 → 0 | 150 → 0 | 3 → 0 | 1 (3) → 0 |

Über den ganzen Lauf rechnet keine Kalkulation, keine Schnittzeit und kein Maschinenvergleich mehr mit Eingaben,
die schon einmal gerechnet wurden (vorher: Schnittzeiten 1572 von 1733 Folgen schon gerechnet).
