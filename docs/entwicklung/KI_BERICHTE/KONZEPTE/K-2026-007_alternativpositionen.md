# K-2026-007 Alternativpositionen – Bestandsaufnahme, Architektur und Plan (C-2026-007, Phase 0)

Stand: 05.12.2026, `main` = ddd1fcf (0.9.655-Reihe, Schema 110 auf `main`, 111 in #824). Nur Doku, kein Code.
Freigegeben 05.12.2026 18:21 UTC: alle Empfehlungen (E1a–E10a), Pakete P1–P6.

## 1. Kurzfassung

Eine Alternative wird eine **eigene Zeile in der Tabelle `positionen`** (vollständige Kopie der Hauptposition inkl.
3D-Netz, Technik, Zusatzarbeiten, Zukauf …) mit einer **Gruppenkennung** zur Hauptposition. Die bestehende zentrale
Weiche `angebot.aktiv(p)` schließt Alternativen aus: damit sind sie automatisch **nicht** im Schnittplan, nicht in
der Kalkulation des Angebots, nicht in der Angebotssumme. Jede Alternative wird in einem eigenen **Austauschlauf**
gerechnet: dasselbe Angebot, aber die Alternative statt der Hauptposition, durch `rechnen.optimieren` +
`rechnen.kalkulation` (wie ein Mengenlauf der Staffeln). Das Ergebnis wird mit Prüfsumme an der Alternative
gespeichert, nur bei Änderungen neu gerechnet und ist damit in versendeten Fassungen reproduzierbar.

## 2. Bestandsaufnahme (Ist)

### 2.1 Datenmodell der Positionen
- `angebot.py:336` `POSITIONEN`: rund 75 Felder je Position (Profil, Werkstoff, Länge, Stück, STEP-Werte, Technik-JSON,
  Zusatz-/Zukauf-JSON, Naht, Baugruppe, Muster, Geometrie …). Neue Felder werden beim Start als Spalten ergänzt
  (`datenbank.py:738`), alte Zeilen bleiben leer.
- Kein Fremdschlüssel zwischen Positionen; Zuordnungen laufen über Text (Satzname, `bg_knoten`). Die interne `uid`
  dient nur dem Abgleich (`teilen.py`) und wird beim Lesen entfernt (`datenbank.py:3515`).
- Positionsnummer `pos` ist eine ganze Zahl; `nr` ist die interne Reihenfolge.
- Das 3D-Netz liegt getrennt je Position-ID (`netz_speichern`).

### 2.2 Kalkulationsablauf
- Das Angebot rechnet **gemeinsam**: `rechnen.optimieren` legt alle Positionen gleicher Abmessung/Werkstoff auf
  Stangen (`gruppen_bilden`, `rechnen.py:931`), `rechnen.kalkulation` (`rechnen.py:5276`) verteilt Rüsten Maschine,
  Rüsten je Abmessung, Stangenwechsel, Fracht, Preisschicht (Rabatt, Rundung, Mindestpreis …) über alle Positionen.
- Folge: Der Preis einer Position hängt von den anderen Positionen ab. Eine Alternative kann **nicht** sinnvoll
  „neben“ der Hauptposition im selben Lauf stehen (sie würde Stangen und Rüsten teilen und die Summe verfälschen).
- Inaktive Positionen (`angebot.aktiv(p)` False, `angebot.py:177`) bekommen in der Kalkulation `None`-Zeilen; der
  Index der Positionsliste bleibt erhalten. `aktiv` wird als `position_aktiv` in `rechnen`, `ausgabe`,
  `angebot_ausgabe`, `angebot_fenster`, `fracht_seite`, `etiketten`, `lieferschein`, `reklamation`, `auftraege`,
  `angebot_check` benutzt.
- Vorbild für einen getrennten Lauf: `staffeln.stufe_lauf` (`staffeln.py:756`) rechnet eine geänderte
  Positionsliste komplett (Fracht, Optimieren, Kalkulation, Bausteine je Position), mit Prüfsumme (`_gemeinsam`,
  `kennung`, `veraltet`) gegen unnötige Läufe.

### 2.3 Angebotssumme und PDF
- `ausgabe.angebot` (`ausgabe.py:341`) baut die Zeilen aus aktiven Positionen; `netto` = Summe der Zeilen
  (`ausgabe.py:514`). Staffeln hängen als Unterliste an der Zeile (`staffeln` je Zeile) und gehen nicht in die
  Summe – dasselbe Muster passt für Alternativen.
- PDF: `pdf.py` (klassisch) und `akte_pdf.py`/`angebotsakte.py` (Angebotsakte, Kunde S. 1–2, intern S. 3–7) lesen
  diese Zeilen.

### 2.4 Duplizieren und Ändern
- `position_kopie.py`: kopiert eine Position mit allem (Technik, Zusatz, Zukauf, Naht, STEP-Merkmale, 3D-Netz,
  Staffeln), Artikelnummer eindeutig, Preis neu aus der Kalkulation.
- `angebot_fenster.wand_aendern` (`angebot_fenster.py:7802`): andere Wandstärke bei gleichem Außenmaß, Profil aus den
  Stammdaten oder neu, danach `profil_gewechselt` (Enden und Konturen aus der STEP neu, Geometrie bleibt).
  Achtung: Option „alle der Abmessung“ würde heute auch Alternativen erfassen – muss sie ausschließen.
- `fuer_markierte_setzen`: Werkstoff/Oberfläche für markierte Positionen.

### 2.5 Fassungen, Versand, Varianten
- `angebot_fassung` (`datenbank.py:3141`): Kopie mit Nummer -2, -3 …, alte Fassung bekommt `ersetzt_durch`.
  Kopiert alle Positionen (Text-Zuordnungen bleiben gültig).
- Verschickte Angebote: Vorgang „Verschickt“, Betrag je Position festgeschrieben (`preisbasis`), Angebotsakte
  speichert Kalkulationsdaten je Version.
- `angebot_varianten.py`: Varianten A–E des **ganzen** Angebots (nur Kalkulationswerte wie Gewinn, Rabatt und
  Was-wäre-wenn-Preise), ändern keine Positionen. Bleibt unverändert; die neue Funktion heißt durchgehend
  „Alternative“, um Verwechslung zu vermeiden.

### 2.6 Wer liest Positionen
- `db.positionen(angebot_id)` wird in 52 Modulen aufgerufen (Auftrag, Fertigung, Etiketten, Lieferschein,
  Materialbedarf, Bestellung, Nachkalkulation, KI-Lernen, Statistik …).
- 46 Stellen in 26 Modulen lesen `positionen` per eigenem SQL (u. a. `teilekatalog`, `wiederholteile`, `vertrieb`,
  `einsichten`, `lst_lernen`, `ki_wissen`, `auftraege`, `auftrag_qs`, `material_seite`, `zukauf_seite`,
  `rueckverfolgung`, `teilen`, `archiv`, `aenderungsverlauf`).
- Diese Leser dürfen Alternativen fast nie sehen (sonst doppelte Teile in Auftrag, Materialbedarf, Statistik).

## 3. Architektur

### 3.1 Datenmodell (E1)
Alternative = eigene Zeile in `positionen`, vollständige Kopie. Neue Felder (alle leer = normale Position, ältere
Angebote unverändert):

| Feld | Inhalt |
|---|---|
| `alt_gruppe` | Kennung der Gruppe (Text, beim Erstellen vergeben); Hauptposition und alle Alternativen tragen sie |
| `alt_kennung` | leer = Hauptposition, sonst Buchstabe „A“, „B“ … (Anzeige „10A“) |
| `alt_status` | `offen`, `ausgewählt`, `abgelehnt`, `inaktiv`, `ersetzt` (frühere Hauptposition) |
| `alt_titel` | Kurztext, z. B. „Wandstärke 4 mm“; Vorschlag aus den Unterschieden, änderbar |
| `alt_protokoll` | JSON: Ausgangswerte der Hauptposition beim Erstellen und jede kalkulationsrelevante Änderung (Feld, alt, neu, Zeit, Benutzer, Kalkulationsversion) |
| `alt_ergebnis` | JSON: letzter Austauschlauf (Bausteine, Stückpreis, Gesamtpreis, Gewicht, Zeiten, Kennung/Prüfsumme, Zeitpunkt, Programmversion) |
| Kopf `alt_darstellung` | PDF-Darstellung je Angebot (leer = Einstellung) |

Die Verknüpfung läuft über Text, nicht über IDs: Fassungen, Kopien und der Abgleich zwischen Plätzen behalten sie.
Keine gemeinsam genutzten veränderlichen Daten: Netz, Technik, Zusatz usw. sind echte Kopien.

### 3.2 Ausschluss aus dem Angebot
- `angebot.aktiv(p)` liefert für `alt_kennung` gesetzt immer False → nicht im Schnittplan, nicht in der Kalkulation,
  nicht in Summe, Fracht, Etiketten, Lieferschein (eine Stelle, alle Rechenwege).
- `db.positionen(angebot_id)` liefert standardmäßig **nur Hauptpositionen**; `mit_alternativen=True` nur für
  Angebotsfenster, Ausgabe/PDF/Akte, Kopie/Fassung, Abgleich, Fassungsvergleich. So bleiben die 52 Aufrufer ohne
  Änderung richtig.
- Die 46 SQL-Stellen werden einzeln geprüft und wo nötig um `alt_kennung IS NULL` ergänzt. Ein Test hält eine
  geprüfte Liste aller SQL-Stellen auf `positionen` fest (neue Stelle ohne Eintrag = roter Test), wie
  `test_zugang_rechte`.

### 3.3 Rechenweg „Austauschlauf“ (E2)
`alternativen.rechnen(kopf, positionen, alt, …)`: Positionsliste des Angebots, Hauptposition inaktiv, Alternative
aktiv, sonst alles gleich → Fracht, `rechnen.optimieren`, `rechnen.kalkulation` → Bausteine der Alternative
(Material, Fertigung, Rüsten-Anteil, Zusatzarbeiten, Zukauf, Selbstkosten, Verkauf, Stückpreis) wie bei Staffeln
(`staffeln._bausteine_teil`). Damit gilt: Der Preis der Alternative ist genau der Preis, den die Position hätte, wenn
der Kunde die Alternative wählt. Zusätzlich: Angebotssumme mit Alternative (Differenz zur heutigen Summe).
- Prüfsumme über Angebotskopf, alle Positionen, Stammdaten und Einstellungen (Muster `staffeln._gemeinsam`):
  gleiche Eingaben = gespeichertes Ergebnis, kein neuer Lauf; sonst „veraltet“ und Neuberechnung im Hintergrund.
- Leistung: ein Lauf je geänderter Alternative, im Hintergrund (Oberfläche blockiert nicht), Merker der Kalkulation
  greifen für unveränderte Gruppen. Messung im PR (großes Angebot, z. B. 98 Teile + 3 Alternativen).

### 3.4 Geometrie (E10, GRUNDREGEL)
- Werkstoff, Oberfläche, Bearbeitungen, Stückzahl: Geometrie bleibt gültig, Netz und STEP-Werte werden kopiert.
- Wandstärke bei gleichem Außenmaß: vorhandener Weg `profil_gewechselt` (Enden/Konturen aus der STEP neu); Kontur
  bleibt 100 % wie STEP.
- Anderes Außenmaß/andere Form: Die STEP passt nicht mehr. Die Alternative wird als „nur kalkuliert“ gekennzeichnet
  (vorhandenes Feld `geometrie`), Schneidweg und Konturen bleiben die Werte der Hauptposition (Näherung, Hinweis im
  Status und im Vergleich), Konturen werden **nie** skaliert oder verschoben. Mit neuer STEP („3D aus STEP
  nachladen“) wird sie wieder ein normales Teil.

## 4. Oberfläche

- Positionsliste: Alternativen direkt unter ihrer Hauptposition, eingerückt, eigene Farbe, Pos. „10A“, Preis-Spalte
  mit dem Preis der Alternative und dem Zusatz „Alternative“ (nicht in der Summenzeile). Schalter „Alternativen
  anzeigen“.
- Rechtsklick-Untermenü „Alternativen“ (`positionsmenue.py`): Alternative erstellen …, Alternative duplizieren,
  Alternativen vergleichen …, Als Hauptposition übernehmen …, In eigenständige Position umwandeln, Status
  (ausgewählt / abgelehnt / inaktiv), Alternative löschen. „Bearbeiten“ = die vorhandenen Editoren an der Zeile der
  Alternative (Rohr, Blech, Baugruppe, Satz in 3D, Zusatzarbeiten, Material …).
- Fenster „Alternative erstellen“: Titel, Werkstoff, Wandstärke, Abmessung, Oberfläche, Stückzahl; mehrere Zeilen
  auf einmal möglich (A, B, C in einem Schritt). Danach sind alle normalen Bearbeitungen an der Alternative möglich.
- Vergleichsfenster: Spalten Hauptposition | A | B …, Zeilen Werkstoff, Abmessung, Wandstärke, Gewicht, Material-,
  Fertigungs-, Bearbeitungskosten, Selbstkosten, Verkaufspreis, Preis je Stück, Differenz € und %, Laserzeit,
  Hinweise; nur aus den gespeicherten Kalkulationsdaten, veraltete Spalten markiert.
- Modulregel: Funktion schaltbar (`funktionen.an("alternativen")`), aus = nirgends sichtbar, Daten bleiben.

## 5. PDF und Ausgaben

- `ausgabe.angebot` liefert je Zeile eine Unterliste `alternativen` (wie `staffeln`); `netto` bleibt die Summe der
  Hauptzeilen. Test: Summe mit und ohne Alternativen identisch.
- Darstellung A (Standard, E4): unter der Hauptposition „Alternative 10A: <Text> – <Preis> € / Stück“.
  Darstellung B: eigene Zeile „10A (Alternative)“ mit eigenem Text, Menge, Preis; Gesamtspalte mit Hinweis „nicht in
  der Summe“. Einstellung + je Angebot wählbar.
- Ins PDF kommen nur Alternativen mit Status `offen` oder `ausgewählt`; `abgelehnt`, `inaktiv`, `ersetzt` nie.
- Angebotsakte: Kundenteil wie oben, interner Teil Kalkulation je Alternative; Kalkulationsdaten der Version
  enthalten `alt_ergebnis` → reproduzierbar.
- CSV-/ERP-Export, Materialanfrage, Auftrag, Werkstattpapiere: nur Hauptpositionen (über 3.2).

## 6. Kaufmännisches (E5)

- Status `ausgewählt` markiert die Kundenentscheidung, ändert aber noch keine Summe.
- „Als Hauptposition übernehmen“: Im **Entwurf** tauscht das Programm in einem Schritt (eine Transaktion,
  Rückgängig): Alternative wird Hauptposition, bisherige Hauptposition bleibt in der Gruppe mit Status `ersetzt`
  (nicht im PDF, nachvollziehbar). Bei **Verschickt/Beauftragt** zuerst eine neue Fassung (-2), Tausch nur dort; die
  versendete Fassung bleibt unverändert.
- „In eigenständige Position umwandeln“: Gruppe lösen, neue Positionsnummer am Ende, zählt ab dann in die Summe.
- Auftrag aus Angebot: nur Hauptpositionen (Hinweis, wenn eine Alternative `ausgewählt` aber nicht übernommen ist).

## 7. Pakete und Tests

Je Paket ein Entwurfs-PR, nacheinander; Merge je PR nur mit Patricks Freigabe.

| Paket | Inhalt | Tests (Szenario-Nr. aus dem Auftrag) |
|---|---|---|
| P1 Datenmodell + Rechenkern | Felder, Schema +1, `aktiv()`, `db.positionen(mit_alternativen)`, SQL-Stellen + Wächtertest, `alternativen.py` (erstellen, duplizieren, löschen, Austauschlauf, Prüfsumme, umwandeln, übernehmen), Protokoll | 1–13, 15, 16, 18, 20, Regression bitgleich |
| P2 Oberfläche | Positionsliste, Untermenü, Erstellen-Fenster, Hintergrundrechnung, Editoren an Alternativen, „alle der Abmessung“ ohne Alternativen | 17 (Absturz: Wiederherstellung), 19 (zwei Plätze, optimistische Sperre) |
| P3 Vergleich | Vergleichsfenster, Differenzen, Export in die Akte (intern) | Vergleich aus echten Kalkulationsdaten |
| P4 Kaufmännisch | Status, Übernahme mit Fassung, Auftrag nur Hauptpositionen | 12 (mit Fassung), versendete Fassung bitgleich |
| P5 PDF/Akte | Darstellung A/B, Summe, Akte, Fassungsvergleich | 14, 15 |
| P6 Was-wäre-wenn (E9) | Fenster „Ausführungen durchspielen“: Tabelle mit Szenarien (Werkstoff, Wand, Oberfläche, Stück), jede Zeile über denselben Austauschlauf, nur im Speicher; markierte als Alternativen übernehmen | Szenario = gespeicherte Alternative bitgleich |

Bedienungsanleitung, Neuerungen und Vorher-Nachher-Bilder in jedem sichtbaren Paket.

## 8. Risiken

| Risiko | Gegenmaßnahme |
|---|---|
| Alternative rutscht in einen Leser (Auftrag, Material, Statistik) | Standardfilter in `db.positionen`, geprüfte SQL-Liste mit Wächtertest |
| Doppelte Berechnung / Summe falsch | `aktiv()` als einzige Weiche; Test Summe mit/ohne Alternativen gleich |
| Preis der Alternative weicht von echter Übernahme ab | Austauschlauf = identische Rechnung; Test: Übernehmen ergibt exakt den angezeigten Preis |
| Laufzeit großer Angebote | Prüfsumme, Hintergrund, nur geänderte Alternativen; Messung im PR |
| Schemakonflikt mit #824/#826/#832 | Schema erst direkt vor dem Merge festlegen (main + 1) |
| Staffel-Prüfsumme (`staffeln._gemeinsam`) sieht neue Felder | Alternativen aus dem Hash der Staffeln ausnehmen, mit A-2026-010-Thread abstimmen |
| Positionsnummer doppelt (10 und 10A tragen `pos` 10) | Stellen, die über `pos` zuordnen, nehmen nur aktive Positionen (Staffeln tun das schon); Test |
| Editoren mit Gruppenaktionen („alle der Abmessung“) | Alternativen ausnehmen, Test |

## 9. Entscheidungen für Patrick (Empfehlung jeweils a)

- **E1 Speicherort:** a) eigene Zeilen in `positionen` mit Gruppenkennung (alle Editoren, STEP, 3D, Zusatzarbeiten
  funktionieren sofort) · b) eigene Tabelle (Editoren müssten neu angebunden werden).
- **E2 Preis der Alternative:** a) Austauschlauf (Angebot mit Alternative statt Hauptposition: Rüsten, Stangen,
  Fracht wie bei Kundenentscheidung) · b) Alternative allein wie ein eigenes kleines Angebot (teurer, weil Rüsten
  allein getragen).
- **E3 Nummer:** a) „10A, 10B …“ (gleiche Pos.-Nr. + Buchstabe) · b) eigene Pos.-Nr. (11, 12 …).
- **E4 PDF:** a) Standard Darstellung A (unter der Hauptposition), B je Angebot wählbar; abgelehnte/inaktive nie im
  PDF · b) Standard B.
- **E5 Übernahme:** a) Entwurf: Tausch im Angebot, alte Hauptposition bleibt als „ersetzt“; Verschickt/Beauftragt:
  automatisch neue Fassung · b) immer neue Fassung.
- **E6 Statusnamen:** a) offen / ausgewählt / abgelehnt / inaktiv (+ intern „ersetzt“) wie im Auftrag.
- **E7 Sätze und Schweißbaugruppen:** a) zuerst Einzelpositionen (Rohr, Blech, Dreh-/Frästeil, Zukaufteil), ganze
  Sätze/Baugruppen als Alternative in einem späteren Paket · b) gleich mit.
- **E8 Staffeln:** a) Alternative hat eigene Stückzahl, keine Staffeln je Alternative (später nach C-2026-005) ·
  b) Staffeln je Alternative gleich mit.
- **E9 Was-wäre-wenn:** a) als Paket P6 bauen (nutzt denselben Austauschlauf, geringer Zusatzaufwand) · b) weglassen.
- **E10 Andere Abmessung:** a) Alternative „nur kalkuliert“ mit Schneidweg/Konturen der Hauptposition und Hinweis,
  Geometrie nie skaliert; neue STEP macht sie wieder normal · b) andere Abmessung nur mit neuer STEP zulassen.
