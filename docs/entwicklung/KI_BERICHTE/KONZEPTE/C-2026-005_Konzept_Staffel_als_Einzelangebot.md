# KONZEPT C-2026-005: Jede Staffel ein vollständiges Einzelangebot

| Feld | Inhalt |
|---|---|
| Auftrag | C-2026-005 ([Auftragsdatei](../../KI_AUFTRAEGE/CLAUDE/C-2026-005_Mengenstaffeln_als_vollstaendige_Einzelangebote.md)) |
| Grundlage | [Phase-0-Bericht mit Feldmatrix](../ANALYSEN/C-2026-005_Phase0_Bestandsaufnahme_Staffeln.md) |
| Stand | `main` `1f88e0f`, Version 0.9.651, Schema 110 |
| Verfasser / Datum | Claude / 04.12.2026 |
| Status | **Entwurf zur Freigabe.** Entscheidungen E1–E6 in Kapitel 11. Keine Schema-, Nummern- oder Programmänderung vor Freigabe |

## 1. Grundsätze

1. **Ein Rechenkern.** Die Stufe rechnet weiter mit `rechnen.optimieren` / `rechnen.kalkulation` und der
   Preisschicht des Angebots (heute schon so). Neu ist nur, dass der **ganze** Angebotskopf je Stufe überlagert wird.
2. **Ein Ausgabeweg.** Das Einzelangebot entsteht mit `ausgabe.angebot` + `pdf.angebot_pdf` wie jedes Angebot,
   kein zweites PDF-Layout.
3. **Eine technische Wahrheit.** Positionen, Geometrie, STEP-Daten, Arbeitsgänge und Zukauf bleiben einmal im
   Hauptangebot. Die Stufe besitzt Mengen, Aktivierung und Angebots-/Kalkulationswerte.
4. **Keine stille Kopplung.** Jedes Feld hat eine sichtbare Herkunft. Änderungen am Hauptangebot an gekoppelten Feldern
   werden angezeigt, individuelle Werte nie überschrieben.
5. **Versendetes bleibt.** Ein erzeugtes/versendetes Stufendokument behält seinen eingefrorenen Stand.
6. **Bitgleich.** Bestehende Stufen ohne neue Werte rechnen nach der Umstellung exakt wie vorher.

## 2. Varianten

### Variante A: Staffel als eigenes Angebot (eigene Zeile in `angebote`, Positionen kopiert)

- Plus: Kopf, PDF, Versand, Mail, Akte, Auftrag funktionieren sofort.
- Minus: N Kopien aller Positionen inkl. STEP-Netze; jede technische Änderung im Hauptangebot muss in N Kopien
  nachgezogen werden (Konflikte, 3D-Netze, Satz-/Baugruppendaten, Nesting je Abmessung). Angebotsliste, Suche,
  Cockpit, Wiedervorlage, Auswertungen und Nummernkreis bekommen künstliche Angebote. Hohes Risiko, große Migration.

### Variante B: Staffel-Datensatz mit vollständigem Angebots-Snapshot

- Plus: keine Duplikate, technische Daten bleiben einmal.
- Minus: Versand, Status, Akte, Auftrag müssten alle einen Staffelkontext lernen. Gefahr einer zweiten
  Angebotslogik in Ausgabe und Auftrag.

### Empfehlung: **Variante B+ (Überlagerung beim Bearbeiten, echte Fassung erst beim Auftrag)**

| Lebensphase | Umsetzung | Wiederverwendet |
|---|---|---|
| Anlegen, Bearbeiten, Rechnen | Stufe = Überlagerung des Hauptkopfs (`staffel_stufen` + Kopf-JSON) | `stufe_lauf`, `rechnen.*` unverändert |
| Prüfen | `angebot_check.punkte` mit Stufen-Kontext | vorhandene Prüfregeln |
| Dokument, Versand, Mail, Akte | Stufen-Kontext an die vorhandenen Ausgabefunktionen (Kap. 7.2) | `ausgabe.angebot`, `pdf.angebot_pdf`, Mail-Dialog, Ablage |
| **Auftrag** | „Stufe beauftragen“ legt eine **echte Fassung** an (wie `angebot_fassung`) mit Kopf und Mengen der Stufe | gesamte Auftragskette (Beauftragt, AB, AV, Produktion, QS, Nachkalkulation) **unverändert** |

Begründung: Solange angeboten wird, gibt es nur eine technische Wahrheit (keine Synchronisation). Sobald der Kunde
eine Staffel bestellt, wird daraus ein normales Angebot, und die ganze Auftragskette läuft ohne Staffel-Sonderweg. Die
Fassung ist seit Schema 52 erprobt (`fassung_basis`, `ersetzt_durch`).

## 3. Datenmodell (nach Freigabe, Schema main+1)

Nur **additive** Spalten in `staffel_stufen`, keine Datenumschreibung:

| Spalte | Typ | Inhalt |
|---|---|---|
| `kopf` | TEXT (JSON) | individuelle Werte der Felder, die es heute in der Stufe nicht gibt (Kopf + fehlende Kalkulationsfelder), z. B. `{"lieferzeit_art": "Wochen", "rabatt": 5}` |
| `kopf_vorlage` | TEXT (JSON) | Werte des Hauptangebots zum Zeitpunkt der letzten Übernahme/Bestätigung (für „Hauptangebot geändert“) |
| `kennung` | TEXT | Unterkennung der Stufe (z. B. `S1`), fest ab dem ersten Dokument |
| `status` | TEXT | Entwurf, gerechnet, veraltet, geprüft, Angebot erstellt, versendet, beauftragt (gerechnet/veraltet wird aus der Prüfsumme abgeleitet, nur die übrigen gespeichert) |
| `versand` | TEXT (JSON) | je erzeugtem Dokument: Zeitpunkt, Datei, Kennung Rechenstand, eingefrorene Preise und Kopf, Empfänger |
| `version` | INTEGER | optimistische Sperre wie bei `angebote` |
| `geaendert` | TEXT | Zeitpunkt |

- Die vorhandenen 31 Spalten bleiben **Speicherort ihrer Felder** (leer = gekoppelt, Wert = individuell, wie heute).
  Neue Felder gehen ins JSON. So rechnen alte Stufen ohne Migration bitgleich.
- **Namenskollisionen (Befund B2/B3):** Im JSON gelten die Namen des Angebotskopfs (`rabatt` = Rabatt in %, `bemerkung`
  = Angebotsbemerkung). Die alten Spalten `rabatt` (Rabatt erlaubt) und `bemerkung` (interne Notiz) behalten ihre
  Bedeutung und heißen in Oberfläche/Code künftig „Rabatt erlaubt“ und „Notiz der Stufe“.
- Die Feldklassen aus der Feldmatrix (E/G/–) stehen als eine Tabelle `STUFE_KOPF_KLASSE` in `staffeln.py`; ein Test
  prüft, dass **jedes** Feld aus `angebot.KOPF` dort klassifiziert ist (neue Kopffelder können nicht still fehlen).
- `staffeln` (Mengenzeilen) bleibt unverändert.

## 4. Fachliche Regeln

### 4.1 Herkunft und Übernahme

Je Feld drei Zustände, in der Oberfläche als kleines Kennzeichen am Feld:

- **Wie Hauptangebot** (leer gespeichert, grau, live gekoppelt; ändert sich der Wert im Hauptangebot, rechnet die
  Stufe neu wie heute und zeigt „Hauptangebot geändert: Gewinn 20 → 25 %“ bis zur Bestätigung).
- **Individuell** (eigener Wert, fett; Änderungen am Hauptangebot berühren ihn nie).
- **Berechnet** (z. B. Fracht berechnet, Nummer, Status; nur Anzeige).

Funktionen im Stufenfenster:

- **„Werte aus Hauptangebot übernehmen …“**: Vorschau-Tabelle Feld | Stufe | Hauptangebot, Häkchen je Feld,
  individuelle Werte standardmäßig **nicht** angehakt.
- **„Auf Hauptangebot zurücksetzen“**: alle bzw. gewählte Felder wieder gekoppelt (mit Bestätigung, Rückgängig möglich).
- Neue Stufe: alles gekoppelt (= Startkopie ohne Doppelablage; die Stufe zeigt die Werte des Hauptangebots).

### 4.2 Positionen

Gemeinsam (Grundsatz 3). Je Stufe: Menge, Aktivierung (Häkchen), Zukauf-EK und Preis von Hand je Zeile (vorhanden).
Wird eine Position gelöscht oder technisch geändert, rechnet die Prüfsumme die Stufe neu (vorhanden); neu ist eine
**Konfliktanzeige** je Stufe: „Pos. 7 gelöscht“ (Mengenzeile ohne Position) bzw. „Pos. 3 geändert seit letztem
Dokument“ mit „Zeile entfernen“ / „Neu rechnen“. Versendete Dokumente bleiben unberührt (4.8).

### 4.3 Fracht je Stufe

Eigene Frachtfelder (Modus, Umlage, PLZ, Land, km, automatisch) als Überlagerung; berechnet wird **über denselben
Frachtweg** (`fracht_angebot.stufe_details` bzw. dessen Nachfolger aus dem Fracht-Thread C-2026-004). Eigener
Tarif-Snapshot nur, wenn Ziel oder Art abweichen; sonst der des Hauptangebots mit der Menge der Stufe (wie heute).
Packplan von Hand gilt nicht je Stufe (Automatik, wie heute). Abstimmung mit dem Fracht-Thread läuft; P5 wird auf
dessen Einstieg aufgesetzt.

### 4.4 Varianten A–E

Bleiben am Hauptangebot. Begründung: Eine Variante ist ein Was-wäre-wenn auf die Werte eines Angebots; die Stufen
sind bereits die Szenarien. Eine Stufe kann über „Werte übernehmen“ die Werte einer Variante bekommen (kleine Ergänzung
in P2, falls gewünscht).

### 4.5 Abruf-/Rahmenangebot

Nur am Gesamtangebot. Begründung: Jahresmenge, Laufzeit und Abrufmengen beschreiben einen Vertrag, nicht eine Menge;
die Stufen eines Abruf-Angebots sind schon heute die Abrufmengen (`StaffelSeite.abrufstufen`).

### 4.6 Allgemeine Zusatzarbeiten

Heute bewusst nicht in der Stufe (`zusatz_global.ohne`). Im **Einzelangebot** der Stufe erscheinen sie wie im
normalen Angebot (Vorgabe Hauptangebot, je Stufe änderbar). Im Staffelblock des Haupt-PDFs bleibt es wie heute.

### 4.7 Auftrag aus einer Stufe

„Stufe beauftragen“ → neue Fassung mit der Stufen-Nummer (Kap. 5), Kopf = aufgelöster Stufenkopf, Positionen der
Stufe mit ihren Mengen, nicht enthaltene Positionen entfallen. Das Hauptangebot bekommt `ersetzt_durch` = diese
Nummer (wie bei einer Fassung), die Stufe den Status „beauftragt“. Die Fassung wird mit dem eingefrorenen Stand des
versendeten Stufendokuments festgeschrieben (`preisbasis`), damit AB und Angebot übereinstimmen. Danach normale Kette.

### 4.8 Versendete Stände

Beim Erzeugen eines Stufendokuments wird der Stand eingefroren (Preise, aufgelöster Kopf, Mengen, Kennung des
Rechenlaufs, Datei). Spätere Änderungen erzeugen „geändert seit Versand“, nie eine rückwirkende Änderung. Der
Versand erscheint zusätzlich im Versandverlauf des Hauptangebots (mit Stufe), damit Wiedervorlage und Nachfassen ihn
sehen.

## 5. Nummernkonzept (Entscheidung E2)

Vorschlag: **Hauptnummer + `-S` + Stufennummer**, z. B. `2026-00042-S1`, `2026-00042-S2`.

- Unterscheidbar von Fassungen (`2026-00042-2`) und vom Auftragsbeispiel `-01` (Befund B4).
- Kein neuer Wert im Nummernkreis (`nummern.py` bleibt unverändert, kein Zähler, keine Reservierung).
- Fassung einer Stufe: `2026-00042-S2-2` (Fassungslogik auf Basis `2026-00042-S2`).
- Vorläufige Hauptnummer (`V-PB-1`): Stufendokumente erst nach endgültiger Nummer (wie heute vor dem PDF).
- ERP-/PPEASE-Nummer: die Stufe übernimmt die des Hauptangebots; Ablage im selben Angebotsordner, Dateiname mit
  `-S1`. Ob das ERP je Stufe eine eigene Nummer braucht, kann nur Patrick sagen (E2).
- Die Kennung wird beim ersten Dokument festgeschrieben (`staffel_stufen.kennung`), damit Umsortieren oder Löschen
  anderer Stufen versendete Nummern nie verschiebt.

## 6. Rechenkonzept

### 6.1 Stufen-Kontext

Neue reine Funktion `staffeln.stufe_kontext(kopf_haupt, stufe) -> kopf_stufe`: Hauptkopf, darüber alle individuellen
Werte (Spalten + JSON), aufgelöst nach `STUFE_KOPF_KLASSE`. Sie ersetzt die heutige Teilüberlagerung `stufe_kopf`;
`stufe_einst` wird zu `rechnen.einstellungen_angebot(kopf_stufe, einst_basis)`. Maschine der Stufe setzt den
Maschinenteil der `zeitbasis` wie `angebot_aendern` beim Hauptangebot.

### 6.2 Rechenlauf (Auftrag Kap. 3.3)

Unverändert `stufe_lauf`: Mengen → Optimierung → Material/Verschnitt → Zeiten → Zusatz/Fremd/Zukauf → Fracht →
Zuschläge, Rabatt, Gewinn, Skonto, Mindestwerte → Netto/MwSt/Brutto → Deckungsbeitrag/Marge → gespeicherter
Rechenstand. Rundung nur an den zentralen Stellen der Kalkulation (unverändert). Sonderwerte der Staffel
(`STAFFEL_EXTRA`) bleiben Zu-/Abschlag auf den Kernpreis.

### 6.3 Prüfsumme

`lauf_kennung` bekommt den **aufgelösten Stufenkopf** (nur rechenwirksame Felder laut Klassentabelle) statt
`LAUF_FELDER`, dazu die heute fehlenden Kopfwerte aus Befund B1. Ein Test prüft: jedes rechenwirksame Kopffeld ändert
die Prüfsumme. Für bestehende Stufen ändert sich die Prüfsumme einmal (ein Neurechnen nach dem Update, Preise
bitgleich; Hinweis in den Neuerungen).

### 6.4 Gleichheit

Erweiterter Gleichheitstest: Für jedes E-Feld der Matrix wird ein Angebot mit diesem Wert und eine Stufe mit
denselben Mengen und demselben individuellen Wert gerechnet; Netto, Brutto, Material, Maschine, Rüsten, Fremdleistung,
Zukauf, Fracht centgenau gleich.

## 7. Abläufe und Ausgabe

### 7.1 Ablauf

```mermaid
flowchart LR
  A[Hauptangebot] -->|Stufe anlegen| S[Stufe: Mengen + Überlagerung]
  S -->|bearbeiten| S
  A -->|Änderung| K{Feld gekoppelt?}
  K -->|ja| R[Stufe neu rechnen + Hinweis]
  K -->|nein| S
  S --> R[Rechenlauf stufe_lauf]
  R --> P[Prüfen: angebot_check mit Stufen-Kontext]
  P --> D[Einzelangebot PDF 2026-00042-S1]
  D --> V[Versand/Mail, Stand eingefroren]
  V -->|Kunde bestellt Stufe| F[Fassung 2026-00042-S1 als normales Angebot]
  F --> AU[Beauftragt, AB, AV, Produktion …]
```

### 7.2 Ausgabekontext

Kleiner Umbau in `angebot_ausgabe.py`: Die Funktionen `angebot_pdf`, `angebot_mail`, Akte und Check lesen Kopf,
Positionen, Kalkulation, Nummer, Ablageziel und „Versand schreiben“ aus einem **Ausgabekontext**. Das Hauptangebot ist
der Kontext ohne Stufe (Verhalten unverändert), die Stufe liefert ihren aufgelösten Kopf, die Positionen mit ihren
Mengen, die Kalkulation ihres Laufs und schreibt Versand/Status an die Stufe (+ Verlauf des Hauptangebots). Damit gibt
es keine zweite PDF- oder Mail-Logik.

### 7.3 Dokumente

- „Angebot für Stufe n erstellen“ im Reiter Staffeln (Kontextmenü + Knopf) und im Stufenfenster.
- Inhalt: nur Positionen und Mengen der Stufe, Kopf/Texte/Sprache/Konditionen/Fracht der Stufe; Preise = gespeicherter
  Rechenstand (Prüfung im Test: PDF-Werte = Rechenstand).
- Optional „Staffelvergleich (PDF)“: alle Stufen nebeneinander; ersetzt die Einzelangebote nicht. Der heutige
  Staffelblock im Haupt-PDF bleibt.

## 8. Oberfläche (Weiterentwicklung `StufeDialog`, keine zweite Verwaltung)

Reiter: **Angebotsdaten** (neu) · Positionen · Kalkulation (alle 19 Felder + Erweitert) · Schnittplan · **Fracht und
Versand** (neu) · Einstellungen (Zahlung, Sprache, Optionen, Texte, Materialpreise) · Übersicht · **Historie** (neu:
Rechenstände, Dokumente, Übernahmen). Felder werden aus den vorhandenen Bausteinen des Angebotskopfs gebaut
(`angebot_oben`/`angebot_kopfband`), nicht neu gezeichnet. Staffelübersicht im Reiter Staffeln bekommt Spalten
Kennung, Status, Netto, Brutto, Stück-/Satzpreis, Kostenblöcke, DB/Marge, „individuell“, Stand. Vorher-Nachher-Bilder
je UI-Paket.

## 9. Migration und Rückwärtskompatibilität

- Schema +1 (Nummer direkt vor dem Merge nach Regel), nur neue Spalten, alle leer = heutiges Verhalten.
- Alte Stufen: gekoppelt wie heute, Preise bitgleich (Test mit gespeicherter Schema-110-Datenbank aus den
  Testdaten). Einmaliges Neurechnen wegen neuer Prüfsumme.
- Archiv (`archiv.py` kopiert `staffel_stufen` spaltenweise), Teilen/Abgleich (`ANGEBOTS_TABELLEN`), Rückgängig
  (`verlauf.py`), Kopieren/Fassung (`staffel_stufe_neu` nimmt nur `EINSTELLUNG_FELDER`!) werden um die neuen Spalten
  ergänzt und getestet. Beim Kopieren/Fassen eines Angebots: `kennung`, `status`, `versand` werden **nicht**
  übernommen (neues Angebot, neue Dokumente).
- Server- und Notbetrieb: keine Besonderheit (gleiche Tabelle, PostgreSQL). Server rechnet nicht.
- Ältere Programmversion an einer neueren Datenbank: wie bei jedem Schema-Sprung Lesemodus.

## 10. Testkonzept (Auftrag Kap. 8, Zuordnung zu Paketen)

| Gruppe | Tests | Paket |
|---|---|---|
| A Gleichheit | je E-Feld Angebot ↔ Stufe centgenau (6.4); bestehende `test_staffel_wie_angebot` bleibt grün | P1, P4 |
| B Unabhängigkeit | Stufe 1 ändern lässt Stufe 2/Haupt unverändert; Haupt ändern: individuell bleibt, gekoppelt meldet; Übernehmen mit Vorschau; Zurücksetzen | P2 |
| C Umfang | Rabatt, Skonto, Ziel, Lieferzeit, Sprache, Ansprechpartner, Lieferadresse, Projekt, Maschine, Stange, Kundenmaterial, Verpackung, Zeugnis, Mindestwert, Muster, Einmalzeile, BG-Darstellung, Fracht mit anderer PLZ/Land/Art, Zusatzarbeiten, Zukauf, Materialpreise | P4, P5 |
| D Dokumente | PDF je Stufe, PDF-Werte = Rechenstand, Sprache/Konditionen, Versand/Archiv, Auftrag aus Stufe, versendeter Stand bleibt | P6, P7 |
| E Fehler | Haupt gelöscht/archiviert, Position geändert/gelöscht, Stufe veraltet, parallele Bearbeitung (Version), Abbruch beim Speichern (Transaktion), PDF-Fehler, Fracht/Material fehlt, Migration Schema 110 | P1, P2, P7, P8 |
| Klassentabelle | jedes Feld aus `angebot.KOPF` klassifiziert; jedes rechenwirksame Feld ändert die Prüfsumme | P1 |

Alle neuen Tests in `tests/alle.py`. Laufzeit: Stufenrechnung bleibt gleich teuer; gemessen vor/nach in P4.

## 11. Entscheidungen für Patrick

| Nr. | Frage | Empfehlung |
|---|---|---|
| **E1** | Architektur | **B+**: Überlagerung beim Bearbeiten, echte Fassung erst beim Auftrag (Kap. 2) |
| **E2** | Nummer der Stufe | **`2026-00042-S1`** ohne eigenen Nummernkreis; ERP-Nummer des Hauptangebots. Falls das ERP je Staffelangebot eine eigene Nummer verlangt: bitte sagen |
| **E3** | Kopplung | gekoppelte Felder folgen dem Hauptangebot **live mit Hinweis** (wie heute), individuelle nie; Alternative: harte Startkopie, die nur per „Übernehmen“ aktualisiert wird |
| **E4** | Kunde je Stufe | **gemeinsam** (anderer Kunde = Angebot kopieren); Ansprechpartner, Lieferadresse je Stufe eigen |
| **E5** | Varianten A–E und Abruf/Rahmen | **nur am Hauptangebot** (Kap. 4.4, 4.5) |
| **E6** | Allgemeine Zusatzarbeiten im Einzelangebot | **ja**, Vorgabe Hauptangebot, je Stufe änderbar; Staffelblock im Haupt-PDF wie heute ohne |

## 12. PR-Aufteilung (je Paket ein kleiner PR, Reihenfolge)

| Paket | Inhalt | Risiko | Hängt ab von |
|---|---|---|---|
| **P1** | Schema +1 (additive Spalten), `STUFE_KOPF_KLASSE`, `stufe_kontext`, Prüfsumme inkl. Befund B1, Archiv/Teilen/Kopieren/Rückgängig, Migrationstest, Klassentest | hoch (Schema) | Freigabe |
| **P2** | Herkunft, „Hauptangebot geändert“, Übernehmen mit Vorschau, Zurücksetzen, Version/Sperre | mittel | P1 |
| **P3** | Stufenfenster: Reiter Angebotsdaten, Kalkulation komplett, Einstellungen, Historie; Staffelübersicht mit Status/Kennung | mittel (UI, Bilder) | P2 |
| **P4** | Alle Kopf-/Kalkulationsfelder rechenwirksam je Stufe, allgemeine Zusatzarbeiten, Gleichheitstests je Feld | hoch (Rechnung) | P1 |
| **P5** | Fracht je Stufe (auf Einstieg des Fracht-Threads), Material der Stufe, Zukauf/Materialstaffeln | mittel | P4, Fracht-Thread |
| **P6** | Ausgabekontext, Einzel-PDF je Stufe, optional Vergleichs-PDF | mittel | P4 |
| **P7** | Check, Versand/Mail, Akte, eingefrorener Stand, „Stufe beauftragen“ → Fassung | hoch (Auftrag) | P6 |
| **P8** | Handbuch, Vorher-Nachher-Seite, UI-Abnahme, Gesamttest Migration | gering | alle |

P3 und P4 können nach P2 bzw. P1 parallel laufen. Jeder PR als Entwurf, Version main+1 direkt vor dem Merge,
Merge nur mit Patricks Freigabe je PR.

## 13. Risiken

- **Rechnung:** jede neue rechenwirksame Überlagerung kann Preise ändern → Gleichheitstest je Feld, bestehende
  Staffeltests müssen unverändert grün bleiben.
- **Prüfsumme:** neue Prüfsumme rechnet alle Stufen einmal neu (Zeit beim ersten Öffnen großer Angebote).
- **Ausgabekontext:** Umbau in `angebot_ausgabe.py` berührt das normale Angebots-PDF → Regressionstest PDF-Inhalt
  Hauptangebot vorher = nachher.
- **Auftrag aus Stufe:** Fassung muss genau die Preise des versendeten Stufendokuments haben → Festschreiben über
  `preisbasis` + Vergleichstest.
- **Parallelarbeit:** Fracht-Thread (C-2026-004) ändert ggf. `fracht_angebot`; P5 erst nach dessen Merge.
