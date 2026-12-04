# ANALYSEBERICHT A-2026-003: Frachtkosten und Packvorschlag – Ist-Analyse

| Feld | Inhalt |
|---|---|
| Auftragsnummer | A-2026-003 (Analyse- und Entwicklungsplan Frachtkosten, mit Ergänzung „Packvorschlag und manuelle Packbearbeitung“) |
| GitHub-Issue | – (Auftrag direkt von Patrick im Projekt-Thread, 03.12.2026) |
| Bereich / Risikostufe | Fracht, Packkern, Angebotskalkulation / **hoch** |
| Analysiert von / am | Claude / 03.12.2026 |
| Stand des Codes | `main` Commit `43670a2`, Version 0.9.618 |
| Art | nur Analyse und Konzept, **keine Programmänderung** |

Zugehörig: Zielkonzept [K-2026-003](../KONZEPTE/K-2026-003_frachtkosten_zielarchitektur.md), Testplan
[T-2026-003](../TESTPLAENE/T-2026-003_frachtkosten_realitaetstest.md), Nachstellung
[A-2026-003_nachstellung.py](A-2026-003_nachstellung.py).

## 1. Fragestellung und Umfang

Patrick meldet: Der Frachtvorschlag passt häufig nicht zur tatsächlichen Sendung, vor allem der **Packvorschlag**, und
die vorgeschlagene Packung lässt sich von Hand nicht ausreichend korrigieren. Gefragt ist nicht „welche Formel ist
falsch“, sondern **welche Annahme über Sendung, Packung oder Vertrag nicht stimmt** und wo das Programm es dem
Anwender schwer macht, eine falsche Annahme zu korrigieren.

Schwerpunkt (P-07 des Auftrags): P0 manuelle Packbearbeitung und Datenintegrität, P1 reale Packfehler, P2 Packregeln,
P3 gemeinsamer Pack-/Frachtweg, P4 Tarife.

## 2. Vorgehen

- Gelesen: `paletten.py` (835 Z.), `packkern.py` (1.129 Z.), `pack_ansicht.py` (599 Z.), `fracht_angebot.py`,
  `fracht_seite.py` (Frachtrechner, Dialog „Fracht berechnen …“), `fracht.py` (Auswahl, `nachrechnen`),
  `palettenschein.py`, `palettenschein_dialog.py`, `fracht_richtwerte.py`, `entfernung.py`, Einstellungen in
  `stammdaten.py`, Tests `test_packkern.py`, `test_pack_rechner.py`.
- Nachgestellt mit synthetischen Teilen (keine Kundendaten): `python3 docs/entwicklung/KI_BERICHTE/ANALYSEN/A-2026-003_nachstellung.py`.
  Das Skript prüft jeden unten als „nachgestellt“ markierten Befund mit `assert` gegen das heutige Verhalten.
- **Nicht** geprüft, weil keine Daten vorliegen: produktive Tarife und Ladehilfsmittel, echte Frachtrechnungen,
  echte Packlisten/Fotos. Die Aussagen sind daher **nicht realitätsgeprüft** (siehe Abschnitt 8).

Kennzeichnung: **Befund** = im Code belegt (Fundstelle) bzw. nachgestellt; **Risiko** = belegter Mechanismus, dessen
Auswirkung von den Betriebsdaten abhängt; **Hypothese** = nur Vermutung, braucht reale Fälle.

## 3. Wie der Packvorschlag heute entsteht (Ist-Zustand)

```
Angebotspositionen ─► paletten.packstuecke()   Packmaß je Teil (Länge × Querschnitt, Baugruppe aus Stammdaten,
                                                Blech/Knickrahmen/Biegerohr als Hüllquader), Gewicht, Werkstoff
                   ─► paletten.traeger_waehlen() Standard-Ladungsträger oder Langgut nach max. Länge
                       (Packkern 3.0: bis „max. Teillänge“ 6.500 mm IMMER Standard, s. K1)
                   ─► packkern.packen()          je Ladungsträger-Art und je Grundwerkstoff Varianten A–D:
                                                einheiten() (U verzahnt, Winkel ineinander, nie Rohr in Rohr)
                                                → Lagen aus Reihen → Stapel → Ladungsträger; geometrische Prüfung
                   ─► hand (palette_hand)        Rezept: variante, artikel{allein, achse}, verschieben[[von, Lage, nach]]
                   ─► lht_liste()                [{lht_id, anzahl, masse, ldm, ladung, kg_max}] → Fracht
```

Drei Aufrufer, drei Wege:

| Aufrufer | Funktion | Ladungsträger-Auswahl | Tarif | Hand-Rezept |
|---|---|---|---|---|
| Frachtrechner / Dialog „Fracht berechnen …“ | `fracht_seite.RechnerSeite.packvorschlag()` (Z. 588–620) | `paletten.guenstigste()`: jeder Standard-Ladungsträger + jede Kartongröße | je Kandidat **neu gewählt** (`fracht.rechnen`) | ja, auf **jeden** Kandidaten (K2) |
| Automatik im Angebot | `fracht_angebot.auto_rechnen()` (Z. 110–182) | erst `paletten.ladung()` mit Standard, danach `_varianten()` → `guenstigste()` | **feste Tarifkopie** des ersten Laufs (`fracht.nachrechnen`) | nein |
| Staffelmengen | `fracht_angebot.sendung_der_menge()` (Z. 362–398) | `_varianten()` | feste Tarifkopie + „alternative“ | ja, wenn gespeichert (H5) |
| Palettenbegleitschein | `palettenschein.zusammenstellen()` (Z. 120–137) | `paletten.packen()` mit Standard/Langgut | – | **nein**, eigenes `max_je` (K3) |

Korrektur zum Auftrag F-01: Die Automatik vergleicht seit #551 (17.11.2026) sehr wohl alle Standard-Ladungsträger und
Kartongrößen (`_varianten`, `fracht_angebot.py:166-176`). Der echte Unterschied ist die **Tarifwahl** (Befund H6).

## 4. Befunde – priorisierte Fehlerliste

### Kritisch (falscher Preis oder unzulässige Versandart)

**K1 – 6-m-Teile landen mit Packkern 3.0 auf der Europalette statt auf Langgut, ohne Hinweis.** *Befund, nachgestellt.*
`paletten.py:501-503`: Mit Packkern 3.0 (Vorgabe „ja“) und offenem Standard-Ladungsträger wird jedes Teil bis
`palette_max_teillaenge` (Vorgabe 6.500 mm, `stammdaten.py:2242`) auf den **Standard** gesetzt; die `max_laenge` des
Ladungsträgers (Richtwert Europalette 3.000 mm, `fracht_richtwerte.py:149`) und der eingestellte Langgut-Träger werden
übergangen. Beispiel: 30 Rechteckrohre 60 × 40 × 6.000 mm → 1 „Europalette“ mit Außenmaß 6.000 × 800 mm, `ldm` 2,0, keine
Meldung; ohne Packkern 3.0 wäre es 1 Langgut. Für die Fracht heißt das: Tarif und Zuschläge einer Europalette für eine
Sendung, die real Langgut/Überlänge ist. Ob ein Tarif das über `ldm` oder Überlängen-Zuschlag fängt, hängt von den
produktiven Tarifdaten ab (Risiko). Hintergrund: Patricks Regel vom 25.11. („lange Teile bis zur max. Teillänge stehen an
der langen Seite über“) widerspricht seiner Regel vom 29.10. („Europalette Teile bis 3.000 mm, längere auf Langgut“).
**Entscheidung nötig** (D-1 in Abschnitt 9).

**K2 – Eine Änderung von Hand wirkt auf jeden Ladungsträger im Vergleich; der Vorschlag kann still auf einen anderen
Ladungsträger springen.** *Befund, nachgestellt.* `fracht_seite.py:596-599` gibt `palette_hand` an
`paletten.guenstigste()`, das jeden Kandidaten mit demselben Rezept packt (`paletten.py:792-796`). Die Schritte nennen
Packstück- und Lagennummern der Packung, die der Anwender gerade sah; auf einer Gitterbox bedeuten dieselben Nummern
etwas anderes oder es gibt sie nicht. Beispiel im Skript: Lage 12 der Europalette auf ein neues Packstück → Europalette
wird 200 €, die Gitterbox-Variante bleibt 120 € (dort gibt es keine Lage 12) → übernommen wird plötzlich „2 Gitterboxen“.
Der Anwender korrigiert eine Palette und bekommt einen anderen Ladungsträger.

**K3 – Palettenbegleitschein und Frachtberechnung packen unterschiedlich.** *Befund (Code).*
`palettenschein.py:134-135` packt mit den **aktuellen** Einstellungen und `max_je`, ohne `palette_hand`; die
Frachtberechnung speichert ihre Einstellungen und die Hand-Änderungen in `fracht_sendung.paletten`
(`fracht_seite.py:1092-1093`). Ändert der Anwender die Packung im Frachtrechner, druckt der Schein trotzdem die
Automatik-Packung. Umgekehrt fließt „max. Stück je Palette“ aus dem Schein nicht in die Fracht. Es gibt damit **zwei
voneinander unabhängige Handkorrekturen** für dieselbe Sendung.

### Hoch (falsches Packstück- oder Gewichtsmodell, Datenintegrität)

**H1 – Hand-Änderungen werden als Rezept gespeichert und bei jeder Neuberechnung erneut angewandt; ungültige Schritte
entfallen still.** *Befund, nachgestellt.* Gespeichert wird nur `{variante, artikel, verschieben}`
(`fracht_seite.py:1093`), nie die entstandene Packung. Beim Öffnen wird neu gepackt; ändern sich Stückzahl, Maße,
Gewicht, Ladungsträgerdaten, Einstellungen oder auch nur die Reihenfolge der Varianten, zeigen die Nummern auf andere
Lagen. `packkern.verschieben()` überspringt unpassende Schritte ohne Meldung (`packkern.py:1030-1031`). Beispiel:
400 Stück, Lage 3 von Packstück 2 verschoben; bei 150 Stück gibt es Packstück 2 nicht mehr → Schritt fällt weg, kein
Hinweis. Die Anforderung P-04 „manuelle Packung nach Neustart identisch“ ist damit **grundsätzlich nicht erfüllbar**.

**H2 – Verschieben über Werkstoff- oder Ladungsträgergrenzen wird angeboten, aber still ignoriert.** *Befund,
nachgestellt.* Die Zielliste enthält alle Packstücke (`pack_ansicht.py:474-476`); `verschieben` arbeitet nur innerhalb
einer Gruppe gleicher Ladungsträger-Art und gleichen Grundwerkstoffs (`packkern.py:1079-1082`, Index außerhalb →
`continue`). Ergebnis: Knopf gedrückt, nichts passiert, keine Meldung.

**H3 – Andere Handgriffe verwerfen alle Lagenverschiebungen ohne Rückfrage.** *Befund (Code).* „Position allein“,
„Lage längs/quer“ und Variantenwahl setzen `verschieben=[]` (`pack_ansicht.py:552, 563, 570`). Eine Variante wechseln
verwirft also mühsam verschobene Lagen.

**H4 – Funktionsumfang reicht für reale Korrekturen nicht.** *Befund (Bedienanalyse, Abschnitt 5).* Nur ganze Lagen
verschiebbar; keine Teilmengen, kein Packstück anlegen/teilen/zusammenführen ohne Lage, kein Ladungsträgerwechsel je
Packstück, keine Außenmaße/Gewichte von Hand, keine Bündel, keine Sicherungsmittel, kein „gesperrt“, keine Historie,
kein Vorher/Nachher. Nur im Frachtrechner-Reiter „Ladung 2D/3D“, nur mit Packkern 3.0.

**H5 – Staffelmengen wenden das Hand-Rezept auf andere Stückzahlen an.** *Befund (Code).* `_varianten` und
`sendung_der_menge` packen mit `d["paletten"]` (`fracht_angebot.py:348, 389`), das `palette_hand` enthält, sobald es im
Dialog gespeichert wurde. Bei anderer Menge gilt H1: Schritte treffen andere Lagen oder entfallen still. Auch
`packmittel()` (`fracht_angebot.py:492`) packt so.

**H6 – Automatik und Frachtrechner wählen den Tarif unterschiedlich; gespeicherte Daten können sich widersprechen.**
*Befund (Code), Auswirkung Risiko.* Rechner: je Kandidat `fracht.rechnen` mit voller Tarifauswahl
(`fracht_seite.py:573-585`). Automatik und Staffel: Varianten mit der festen Tarifkopie des ersten Laufs
(`fracht.nachrechnen`, `fracht.py:1033-1048`) – ein Ladungsträger, für den ein anderer Tarif/Dienstleister günstiger
wäre (z. B. Langgut-Spediteur), wird mit dem falschen Tarif bewertet. Zusätzlich: Gewinnt in `auto_rechnen` die
„alternative“ Versandart, wird nur `gesamt` übernommen, `sendung.lht` und `snapshot` bleiben die der Hauptversandart
(`fracht_angebot.py:166-176`). Betrag und gespeicherte Ladung passen dann nicht zusammen.

**H7 – Lagen mit gemischten Höhen: niedrige Teile tragen die nächste Lage nicht, die Prüfung meldet nichts.** *Befund,
nachgestellt.* `_breite_fuellen` lässt höhere Reihen in eine Lage (`packkern.py:454`); die Lage wird so hoch wie das
höchste Teil. Beispiel: Rechteckrohr 100 × 20 und Quadratrohr 80 × 80 in einer Lage, darüber 60 mm Luft über den
flachen Rohren. `pruefen()` prüft Überschneidung, Breite, Überstand und Höhe, aber nicht Auflage/Stabilität.

### Mittel (Modellannahmen, Richtwerte, Entfernung)

**M1 – Packkern 3.0 packt dicht ohne Bündel-, Umreifungs- oder Kantenschutz-Zugabe.** *Befund (Vorgaben).* Rand 0 mm,
Abstand 0 mm, Zwischenlage 0 mm (`stammdaten.py:2236-2247`); der Füllgrad 0,9 gilt nur für die alte Lagenrechnung.
Ob reale Packungen lockerer sind, ist *Hypothese* (Packfotos nötig).

**M2 – Keine Lastverteilung/Schwerpunkt.** *Befund.* Geprüft wird nur Gesamtgewicht je Packstück (`_passt`,
`packkern.py:590`). Schwere Lagen werden nach unten sortiert (`packkern.py:737-739`), seitliche Verteilung nicht.

**M3 – Richtwerte und Entfernung.** *Befund (bestätigt F-02/F-03 des Auftrags).* Richtwerte sind Marktmediane + 10 %
(`fracht_richtwerte.py:1-25`); Entfernung = Luftlinie PLZ-Mittelpunkt × 1,25 (`entfernung.py:8-19`). Welche Tarife
produktiv aktiv sind, ist **nicht** prüfbar ohne Datenbankauszug (Daten D-2).

**M4 – Automatik ohne gewählte Zusatzleistungen.** *Befund (bestätigt F-06).* `leistungen={}` (`fracht_angebot.py:120`);
nur Zuschläge mit Bedingung „immer“ wirken (`fracht.py:700-738`).

**M5 – Fehlende Maße oder Gewichte ergeben trotzdem einen scheinbar belastbaren Preis.** *Befund (Code).* Ohne Maße
„nur nach Gewicht“, ohne Gewicht „nur nach Lagen“ (`paletten.py:517-520`) – als Hinweistext, nicht als Status. Die
Automatik bricht nur bei fehlendem Gewicht ab (`fracht_angebot.py:132`), nicht bei fehlenden Maßen.

### Niedrig (Darstellung, Bedienung)

**N1** Einstellungstext „Rohre und Profile ineinander verschachteln“ (`stammdaten.py:2250`), obwohl Rohr in Rohr
abgeschaltet ist (`packkern._innen` gibt immer `None`, Regel 25.11.). Text irreführend, Code regelkonform.
**N2** Kennzahl „Prüfung: in Ordnung“ heißt nur „geometrisch ohne Überschneidung“, nicht „versandfähig“.
**N3** Palettenschein „Stück pro Palette“ (Text) wird nur gegen die Gesamtstückzahl geprüft, nicht je Position, und
Abweichungen sind nur ein Hinweis (`palettenschein_dialog.py:332-339`).

### Positiv (bestätigt)

- **Mengenbilanz im Packkern hält**: 300 Zufallsfälle mit 1–4 Positionen und je drei zufälligen Hand-Schritten, keine
  Mengenabweichung (Skript). Teile, die nicht passen, gehen als „Sonderladung“ in eigene Packstücke (`pk.uebrig`).
  Die Integritätsprobleme liegen also beim **Rezept-Modell** (H1–H5), nicht beim Rechenkern.
- Geometrische Prüfung, Werkstofftrennung, nie Rohr in Rohr, reproduzierbar ohne Zufall, schnell (Merker).

## 5. Bedienanalyse Packbearbeitung (P-01)

| Aufgabe aus Anwendersicht | Heute möglich? | Wo / Einschränkung |
|---|---|---|
| Packvorschlag ansehen 2D/3D, Teil anklicken | ja | Frachtrechner › Ladung 2D/3D; nur Packkern 3.0 |
| Variante A–D wählen | ja | verwirft Lagenverschiebungen (H3) |
| Position allein auf eigenes Packstück | ja | ganze Position, keine Teilmenge |
| Längs/quer festlegen | ja | je Position, verwirft Verschiebungen (H3) |
| Ganze Lage auf anderes/neues Packstück | ja | nur gleiche Gruppe (H2), Nummern-Rezept (H1) |
| Teilmenge/einzelne Teile verschieben | **nein** | – |
| Packstück anlegen, teilen, zusammenführen, löschen | **nein** (nur indirekt über Lage → neu) | – |
| Ladungsträger je Packstück ändern | **nein** | nur global „Standard“; Rechner nimmt günstigsten |
| Außenmaß/Gewicht/Höhe von Hand | **nein** | nur Tabelle Ladungsträger im Rechner (Anzahl, Gewicht gesamt) |
| Bündel, Umreifung, Kantenschutz, Holz | **nein** | – |
| „Nicht automatisch packbar“ / Sonderladung von Hand | **nein** | nur automatisch bei Überlänge |
| Packung sperren, Historie, Vorher/Nachher | **nein** | nur „Von Hand zurücksetzen“ |
| Offene Restmenge sehen | **nein** | Bilanz wird nicht angezeigt |
| Max. Stück je Palette | ja, aber **nur im Palettenschein** | wirkt nicht auf die Fracht (K3) |
| Anzahl Ladungsträger in der Frachttabelle überschreiben | ja | trennt Fracht von der Packliste, ohne Hinweis |

Fazit: Die heutige Bedienung erlaubt **Steuerhinweise an den Algorithmus**, aber keinen **Packplan, den der Anwender
besitzt**. Genau daraus entsteht das Gefühl „lässt sich nicht korrigieren“.

## 6. Fehler-Matrix (Prüfschichten aus Auftrag Abschnitt 4)

| Prüfschicht | Programmseite: wo die Annahme entsteht | Befunde | Nachweis braucht |
|---|---|---|---|
| Versandart | `fracht_versandart`, `auto_rechnen`, `guenstigste` | K1, K2, H6 | Versandbelege |
| Absender/Ziel | Kopf `fracht_plz`, Kunde Lieferanschrift | – | Versanddaten |
| Entfernung/Zone | `entfernung.py`, Zonenregeln | M3 | Tarifvertrag/Rechnung |
| Ware | `packstuecke`, `packmass` | M5 | Wiegedaten |
| Packung | `packkern`, Hand-Rezept, Palettenschein | K1–K3, H1–H5, H7, M1, M2 | Packlisten, Fotos |
| Tarif | `tarife_finden`, Tarifkopie | H6, M3 | Tarifblatt |
| Preisstaffel | `grundfracht` | (ungeprüft) | Tarifblatt + Rechnung |
| Zuschläge | `zuschlaege`, Bedingungen | M4 | Rechnung + Vertrag |
| Umlage | `anteile` | (ungeprüft) | Angebotskalkulation |
| Ergebnis | – (keine Nachkalkulation der Fracht) | – | echte Rechnungsbeträge |

## 7. Messwerte

Nur Nachstellung mit synthetischen Teilen (Ausgabe des Skripts, gekürzt):

| Fall | Heute | Erwartet (fachlich) |
|---|---|---|
| K1: 30 × RR 60×40, 6.000 mm | 1 Europalette, 6.000 × 800 mm, ldm 2,0, kein Hinweis | Langgut oder Hinweis „Überlänge“ |
| K2: 250 × QR 40, Lage 12 → neu | Vorschlag springt EUR → 2 Gitterboxen | Europalette mit 2 Packstücken |
| H1: Rezept bei 150 statt 400 Stück | Schritt entfällt, kein Hinweis | Konflikt sichtbar |
| H2: Stahl-Lage auf Edelstahl-Packstück | nichts passiert, kein Hinweis | Ablehnung mit Grund |
| H7: 100×20 neben 80×80 | 60 mm Luft unter der nächsten Lage | Warnung „Auflage“ |
| Mengenbilanz, 300 Zufallsfälle | 0 Abweichungen | 0 |

## 8. Was ohne Betriebsdaten offen bleibt

Die Berechnung ist **nicht realitätsgeprüft**. Ohne echte Frachtrechnungen und Packfälle lassen sich weder Toleranz noch
Hauptursache der Preisabweichung belegen. Die Befunde oben erklären aber, warum ein Anwender einen falschen
Packvorschlag heute nicht dauerhaft korrigieren kann. Das ist unabhängig von den Tarifen.

## 9. Benötigte Entscheidungen und Daten von Patrick

Entscheidungen (mit Empfehlung):

| Nr. | Frage | Empfehlung |
|---|---|---|
| D-1 | 6-m-Rohre: Europalette mit Überstand (Regel 25.11.) oder Langgut ab der `max_laenge` des Ladungsträgers (Regel 29.10.)? | **Entschieden 03.12.2026 (Patrick): Europalette bleibt (Regel 25.11.), Packliste und Fracht zeigen deutlich „Überlänge, Langgut prüfen“** |
| D-2 | Soll der bestätigte Packplan die **eine** Grundlage für Fracht, Palettenschein und Packmittel sein? | ja (K-2026-003) |
| D-3 | Automatik: günstigste zulässige Variante oder Betriebsstandard bevorzugen? | Standard bevorzugen, günstigere nur als Hinweis, bis reale Rechnungen da sind |
| D-4 | Darf die Gruppe „Werkstoff“ von Hand übersteuert werden (z. B. Stahl und Edelstahl mit Zwischenlage)? | nein, nur mit Begründung |

Daten (kurz, anonymisiert genügt):

1. 10 reale Packfälle: Angebotsnummer, Foto oder Skizze der Packung, Packmittel, Außenmaße und Gewicht je Packstück.
2. 20 Frachtrechnungen der letzten Monate mit Zielpostleitzahl (2 Ziffern reichen), Packstücken, Grundpreis und
   Zuschlägen einzeln.
3. Auszug der aktiven Tarife/Ladehilfsmittel aus Einstellungen › Frachtkosten (CSV-Export) oder Bildschirmfoto.
4. Welche Versandarten und Dienstleister wirklich genutzt werden, und ob immer ab einem Versandort.
5. Betriebliche Packregeln: Bündelgröße und -gewicht, Umreifung, Kantenschutz, Zwischenhölzer, was nie zusammen darf,
   maximaler Überstand, wer mit Stapler/Kran lädt.
6. Regelmäßige Zusatzleistungen (Avis, Hebebühne, Zeitfenster) je Kunde, falls vorhanden.

## 10. Empfehlung

1. **Zuerst P0 Packplan als eigenes, gespeichertes Objekt** statt Rezept (K-2026-003, Abschnitt 3): behebt K2, K3, H1–H5
   strukturell und ist die Voraussetzung für jeden Packeditor.
2. **D-1 entscheiden** und K1 als kleinen eigenen PR korrigieren (Regel oder mindestens Hinweis).
3. Danach gemeinsamer Variantenweg für Rechner, Automatik und Staffel (H6), dann Packregeln (H7, M1, M2) gegen echte
   Fälle, zuletzt Tarife.

## 11. Nächster Schritt

Freigabe von Patrick für K-2026-003 (Prioritäten, Phasen, Datenmodell Variante A) und Entscheidungen D-1 bis D-4.
Bis dahin keine Programmänderung.
