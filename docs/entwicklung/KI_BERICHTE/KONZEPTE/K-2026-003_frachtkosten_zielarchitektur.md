# KONZEPT K-2026-003: Packplan, Packeditor und gemeinsamer Frachtweg

| Feld | Inhalt |
|---|---|
| Grundlage | Auftrag A-2026-003, Ist-Analyse [A-2026-003](../ANALYSEN/A-2026-003_frachtkosten_ist_analyse.md) |
| Stand des Codes | `main` Commit `43670a2`, Version 0.9.618 |
| Verfasst | Claude, 03.12.2026 |
| Status | **Entwurf zur Freigabe** – keine Umsetzung vor Patricks ausdrücklicher Freigabe |
| Risiko | hoch (Packlogik, Fracht im Angebotspreis, gespeicherte Angebote) |

## 1. Leitgedanke

Heute ist die Packung ein **Rechenergebnis**, das bei jedem Öffnen neu entsteht; Handkorrekturen sind Steuerhinweise
(„Rezept“) an den Algorithmus. Ziel ist ein **Packplan**, der dem Anwender gehört:

1. Der Packkern macht einen **Vorschlag**.
2. Der Anwender ändert den Plan direkt (Packstücke, Mengen, Ladungsträger, Maße).
3. Der Plan wird **so gespeichert, wie er ist** (Ergebnis, nicht Rezept) und ist die eine Grundlage für Fracht,
   Palettenbegleitschein, Packmittelkosten und Anzeige.
4. Ändert sich die Ware, wird der Plan **sichtbar veraltet** und nie still ersetzt.

Damit lösen sich die Integritätsbefunde K2, K3, H1–H5 strukturell; der Packkern selbst (Mengenbilanz hält) bleibt.

## 2. Gemeinsamer Frachtweg (für Rechner, Automatik, Staffel)

```
Ware (Positionen) ─► Packplan
                       ├─ bestätigt/bearbeitet  → genau dieser Plan
                       └─ keiner / Staffelmenge → Packkern-Vorschlag je zulässigem Packmittel
                    ─► Versandvarianten = (Versandart × Dienstleister × Packplan) nur wenn zulässig
                       (Packstückgrenzen, Länge, Gewicht, Paket-Höchstzahl, Tarif vorhanden)
                    ─► Preis je Variante mit eigener Tarifwahl (fracht.rechnen), Posten getrennt
                    ─► Empfehlung nach Regel D-3 + Datenqualität (Abschnitt 6)
                    ─► Snapshot: Eingaben, Packplan-Fassung, Tarifversion, Rechenweg
```

Eine Funktion `versand_varianten(ware, sendung, daten, packplan=None)` (neues Modul, ohne Qt) ersetzt die drei Wege
`RechnerSeite.packvorschlag`, `auto_rechnen`+`_varianten` und `sendung_der_menge`. Regeln:

- Gleiche Eingaben → gleiches Ergebnis in Rechner und Automatik (Abnahme A-1 im Testplan).
- Tarif wird **je Variante** gewählt, nicht über die Tarifkopie des ersten Laufs (H6). Die Tarifkopie bleibt nur für
  die Reproduzierbarkeit gespeicherter Angebote (alte Snapshots rechnen wie bisher).
- Eine Hand-Packung gilt nur für die Menge, für die sie gemacht wurde. Staffelmengen bekommen den automatischen
  Vorschlag und tragen den Status „Vorschlag“ (H5).
- Gewinnt eine andere Versandart, werden Betrag, Ladung und Tarifkopie **gemeinsam** gespeichert (H6).

## 3. Datenmodell Packplan

### 3.1 Inhalt (JSON)

```json
{
  "fassung": 1,
  "status": "vorschlag | bearbeitet | bestaetigt | veraltet",
  "basis": {"ware": "<Prüfsumme Positionen: id, stueck, laenge, masse, gewicht, werkstoff>",
            "einst": "<Prüfsumme palette_*>", "lht": "<Prüfsumme Ladehilfsmittel>", "version": "0.9.x"},
  "quelle": {"variante": "C", "packkern": 3},
  "packstuecke": [
    {"id": "P1", "nr": 1, "lht_id": "EUR", "typ": "Europalette",
     "inhalt": [{"pos_id": "17", "stueck": 120, "bündel": "B1"}],
     "buendel": [{"id": "B1", "pos_id": "17", "stueck": 40, "umreifung": 2}],
     "sicherung": [{"art": "Kantenschutz", "anzahl": 4}],
     "lagen": "<optional: Lagen/Reihen aus dem Packkern, null = vom Packkern berechnen>",
     "aussen": [1200, 800, 650], "brutto": 512.4,
     "hand": {"aussen": true, "brutto": false, "lagen": false},
     "fest": true, "sonderladung": false, "bemerkung": ""}
  ],
  "offen": [{"pos_id": "18", "stueck": 5}],
  "protokoll": [{"zeit": "2026-12-03T16:40", "benutzer": "pb", "aktion": "teilen", "von": "P1", "nach": "P3",
                 "pos_id": "17", "stueck": 40, "vorher": "<Kurzfassung>"}]
}
```

- **Stabile Packstück-IDs** (`P1`, `P2` …, nie neu vergeben); `nr` ist nur die Anzeige und wird nach Änderungen neu
  durchgezählt, das Protokoll nennt die ID.
- `inhalt` führt **Mengen je Position**, nicht Lagennummern. Geometrie (`lagen`) ist abgeleitet: Ist sie nicht von
  Hand festgelegt, rechnet der Packkern sie für genau diesen Inhalt und diesen Ladungsträger („Packstück mit festem
  Inhalt packen“, neue Einstiegsfunktion, nutzt `packkern.variante` unverändert).
- Von Hand gesetzte Werte (`hand`) gewinnen vor berechneten und sind in jeder Anzeige markiert.

### 3.2 Speicherort – Varianten

| Variante | Beschreibung | Vorteile | Nachteile | Aufwand | Risiko |
|---|---|---|---|---|---|
| **A (empfohlen)** | Packplan als Schlüssel `packplan` in der vorhandenen JSON-Spalte `angebote.fracht_sendung`; Palettenschein liest ihn von dort | keine Schemaänderung, alte Angebote unverändert (fehlt = Verhalten wie heute) | ein Plan je Angebot (nicht je Lieferung) | klein | niedrig |
| B | eigene Tabelle `packplaene` (Angebot, Fassung, Status, JSON, Benutzer, Zeit) | Versionen, Teillieferungen, Abfragen | Schema +1, Abgleich/Notbetrieb anpassen | mittel | mittel |

Empfehlung A jetzt, B erst, wenn Teillieferungen gebraucht werden. Keine Datenbankmigration in der ersten Stufe.

### 3.3 Harte Invarianten (P-04)

Eine reine Prüffunktion `packplan.pruefen(plan, ware, lht)` läuft nach **jeder** Änderung, beim Laden und vor dem
Speichern:

1. Je Position: `Σ inhalt.stueck + offen.stueck == Angebotsstückzahl`.
2. Keine negative Menge, kein Inhalt ohne Packstück, kein Packstück ohne Ladungsträger.
3. Kein Teil doppelt (Summe je Position ≤ Stückzahl, Bündel ⊆ Inhalt).
4. Grenzen je Packstück: Nutzlast/Brutto, Höhe, Breite (nie Überstand kurze Seite), Überstand lange Seite, max. Länge,
   Paketgrenzen; Werkstofftrennung; nie Rohr in Rohr.
5. Geometrie, wenn vorhanden: `packkern.pruefen` (Überschneidung) + neu **Auflageprüfung** (H7).

Änderungen sind **atomar**: Kopie → Aktion → Prüfung → übernehmen oder komplett verwerfen mit Grund in Klartext. Verstöße
gegen 1–3 sind nie speicherbar. Verstöße gegen 4–5 dürfen nur mit Begründung als „Sonderladung“ bestätigt werden.

### 3.4 Status und Veralten

| Status | Entsteht | Fracht nutzt | Anzeige |
|---|---|---|---|
| vorschlag | Packkern | ja | „Vorschlag (automatisch)“ |
| bearbeitet | jede Hand-Aktion | ja | „von Hand bearbeitet, n Änderungen“ |
| bestaetigt | Knopf „Packung bestätigen/sperren“ | ja, Neuberechnung ersetzt sie nie | Schloss |
| veraltet | `basis.ware` passt nicht mehr (Menge, Maß, Gewicht, Position neu/weg) | ja, mit Warnung „Packung prüfen“, Fracht-Status „Unvollständig“ | Konfliktliste: was sich geändert hat, Restmengen |

Bei „veraltet“ bietet das Programm an: offene Mengen in passende Packstücke einsortieren (Packkern füllt nur Reste) oder
Vorschlag neu, **mit Rückfrage** und Vorher/Nachher. Nie still.

## 4. Packeditor – Bedienkonzept (P-03)

Ort: Frachtrechner-Reiter „Ladung 2D/3D“ wird zum Fenster **„Packplan“** (auch aus Palettenschein und Angebot
erreichbar). Aufbau:

```
┌ Kopf: Status · Variante · [Vorschlag neu…] [Bestätigen 🔒] [Rückgängig] [Wiederholen] [Vorher/Nachher] ┐
├ links: Baum Packstücke                    ├ Mitte: 2D/3D des gewählten Packstücks ├ rechts: Eigenschaften ┤
│  P1 Europalette 512 kg 1200×800×650  ✓    │  (wie heute, Klick wählt Teil/Lage)   │  Ladungsträger ▼      │
│   ├ Pos. 10 × 120 (3 Bündel)              │  Konflikte rot markiert               │  Außenmaß [von Hand]  │
│   └ Pos. 20 × 8                           │                                        │  Gewicht  [von Hand]  │
│  P2 Langgut …                             │                                        │  Sicherung + Bündel   │
│  ⚠ Offen: Pos. 30 × 5                     │                                        │  Bemerkung, Sonderl.  │
└ unten: Bilanz je Position (Soll · gepackt · offen) und Fracht live: Packstücke, ldm, Stellplätze, € ──────────┘
```

### 4.1 Funktionen nach Stufen

| Stufe | Inhalt (Auftrag P-03) | Geometrie | Aufwand* |
|---|---|---|---|
| **E1 Zuordnung** | A Packstücke anlegen/löschen/teilen/zusammenführen, Ladungsträger je Packstück, Typ inkl. Sonderladung; B Position ganz/Teilmenge zuordnen, verteilen („100 auf 3“), zusammenfassen, Restmengen; Ziehen im Baum zwischen Packstücken mit Mengenabfrage; E Protokoll, Rückgängig, Sperren, Vorher/Nachher | Packkern berechnet je Packstück mit festem Inhalt | 6–8 Tage |
| **E2 Reale Verpackung** | D Bündel (Stück, Umreifungen), Sicherungsmittel je Packstück (aus Packmitteln, Kosten fließen in Packmittelkosten), Maße/Gewicht von Hand, „nicht automatisch packbar“ | wie E1 | 3–4 Tage |
| **E3 Lagen** | C Lage/Reihe umordnen, Orientierung je Lage, Zwischenlage sichtbar, Auflageprüfung (H7), Konflikte markieren | Lagen gespeichert (`lagen`) | 5–7 Tage |
| E4 Frei | Teile/Bündel frei ziehen mit Kollisionsprüfung | freie Koordinaten | 8–12 Tage, **erst nach Bedarf** |

\* Schätzung inkl. Tests und Anleitung, ohne Wartezeit auf Daten. E1+E2 decken nach der Bedienanalyse die meisten
Korrekturen ab, die Patrick beschreibt (falsche Anzahl/Art Packstücke, falsch gemischt, falsches Gewicht/Maß). E4 ist
teuer und für die Fracht nicht nötig (die braucht Außenmaß und Gewicht je Packstück).

### 4.2 Wichtige Abläufe

- **Teilmenge verschieben**: Zeile ziehen oder „Verschieben …“ → Menge (Vorgabe: alle) → Ziel (bestehend/neu/neuer
  Ladungsträger) → Prüfung → Packkern packt Quelle und Ziel neu → Fracht live.
- **Teilen**: „Packstück teilen“ → gleichmäßig oder nach Mengen → neue IDs → Bilanz bleibt.
- **Zusammenführen**: nur wenn Prüfung 3.3 (4) besteht, sonst Grund („Höhe 1.310 > 1.200 mm“).
- **Versandart wechseln**: Packplan bleibt; nur wenn er für die neue Versandart unzulässig ist (z. B. Paket), Hinweis
  mit Angebot „Vorschlag für Paket“ – nie still verwerfen.
- **Neuberechnen**: bei „bearbeitet/bestätigt“ immer Rückfrage mit Vorher/Nachher; bestätigte Packstücke (`fest`)
  bleiben, der Packkern füllt nur offene Mengen.

### 4.3 Übergang vom heutigen Rezept

Alte Angebote mit `palette_hand` öffnen wie heute (Rezept wird einmal ausgeführt), danach wird das Ergebnis als
Packplan „bearbeitet“ übernommen und gespeichert. Ohne Packplan rechnet alles bitgleich wie heute (Regressionstest).

## 5. Packregeln (P2) – erst mit echten Fällen ändern

Vorschlag, was gegen die Packfälle geprüft wird, **ohne vorher Werte zu ändern**:

- K1: Europalette mit Überstand bleibt (D-1 entschieden 03.12.2026), nur Hinweis.
- Auflage: Lage darf nur Teile gleicher Höhe ±x mm mischen oder braucht Zwischenholz (H7).
- Bündel als Packeinheit (Stück und Gewicht je Bündel aus Betriebsregel), Zugabe für Umreifung/Kantenschutz statt
  Abstand 0 (M1).
- Lastverteilung grob: Schwerpunkt der Lage in der mittleren Hälfte (M2).
- Bewertung der Varianten nach realen Kosten (Fracht + Packmittel + Packzeit), nicht nur Anzahl Packstücke.

## 6. Datenqualität und Vertrauensstatus (F-07)

Jedes Frachtergebnis trägt **einen** Status mit Gründen als Text (nicht nur Farbe):

| Status | Bedingung (alle) | Beispiele für Gründe |
|---|---|---|
| Vertragspreis | Tarif mit Quelle und Gültigkeit, Packplan bestätigt, Maße+Gewichte vollständig, km nicht geschätzt oder Tarif nach Zone | – |
| Berechnet | Tarif gültig, aber Packplan nur Vorschlag oder km geschätzt | „Packung nicht bestätigt“, „Entfernung aus PLZ geschätzt (±10 %)“ |
| Richtwert | Tarif ist RICHTWERT | „Marktwert 10/2026, kein Spediteursangebot“ |
| Unvollständig | Maße/Gewicht fehlen, Packplan veraltet, Pflichtleistung offen | „Maße fehlen Pos. 30“, „Packung veraltet“ |
| Manuell bestätigt | Betrag von Hand mit Beleg/Begründung | „Angebot Spedition vom …“ |

Angebot, PDF, CSV und Staffel zeigen denselben Status aus dem gespeicherten Stand.

## 7. Fracht-Nachkalkulation (6.4)

Nach Versand im Palettenschein (Status „Versendet“) optional: tatsächliche Fracht € (Rechnung), Dienstleister,
Packstücke. Gespeichert neben dem Packplan (Variante A: in `fracht_sendung.ist`). Auswertung: Differenz €/% je
Prüfschicht (Ursache wählbar aus der Fehler-Matrix). **Keine** automatische Änderung von Tarifen; Vorschläge nur zur
Freigabe.

## 8. Umsetzungsplan und Reihenfolge

| Paket | Inhalt | Abhängig von | Aufwand | PR |
|---|---|---|---|---|
| P0a | K1: Packkern-Regel bleibt (D-1, Patrick 03.12.), neu deutlicher Hinweis „Überlänge, Langgut prüfen“ in Packliste, Fracht und Status „Berechnet“ | – | 0,5–1 Tag | eigener kleiner PR |
| P0b | Modul `packplan.py`: Datenmodell, Invarianten, Aktionen (ohne UI), Übergang Rezept → Plan, Tests | Freigabe | 3–4 Tage | 1 |
| P0c | Packeditor E1 + Anbindung Fracht/Palettenschein/Packmittel an den Packplan | P0b | 4–5 Tage | 1 |
| P0d | E2 Bündel, Sicherung, Maße/Gewicht von Hand | P0c | 3–4 Tage | 1 |
| P1 | Reale Packfälle gegen Plan auswerten (Testplan Teil B) | Daten 1 | 1–2 Tage | Bericht |
| P2 | Packregeln (Auflage, Bündel, Lastverteilung) nach Befund | P1, Freigabe | 3–5 Tage | 1–2 |
| P3 | gemeinsamer Variantenweg `versand_varianten`, Status-Modell | P0c | 3–4 Tage | 1 |
| P4 | Tarife/Zuschläge/Entfernung gegen Rechnungen, Nachkalkulation | Daten 2–3 | 3–5 Tage | 1–2 |
| E3/E4 | Lagen- bzw. freie Geometriebearbeitung | Bedarf nach P0d | 5–12 Tage | je 1 |

Jeder PR: eigene Version, Anleitung, Vorher-Nachher-Bilder, Regressionstest „ohne Packplan bitgleich“.

## 9. Freigabepunkte

1. Leitgedanke „Packplan statt Rezept“ und Variante A (keine Schemaänderung).
2. Stufen E1+E2 zuerst, E3/E4 zurückgestellt.
3. Entscheidungen D-1 bis D-4 aus der Ist-Analyse.
4. Reihenfolge P0a → P0b → P0c → P0d → P3, P1/P2/P4 sobald Daten vorliegen.
