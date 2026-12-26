# Berechnungsinventar (M0, Schritt 3)

Stand `main` 0.9.825. Die Formeln selbst stehen vollständig und aus dem Programm erzeugt in
[docs/KALKULATION_FORMELN.md](../KALKULATION_FORMELN.md) (Parameter-Tabellen über `python docs/erzeuge_formeln.py`);
das Verfahrensinventar mit Genauigkeitsklassen in
[ALGORITHMUS_AUDIT_2026.md](../system-audit/ALGORITHMUS_AUDIT_2026.md) Abschnitt 4. Diese Datei ordnet beides für die
Zielarchitektur und doppelt die Formeln bewusst nicht (Regel „keine doppelten Berechnungsfunktionen“ gilt auch für Doku).

## 1. Rechenkette (Reihenfolge wie im Programm)

```
Eingabe (Editor, STEP-JSON, DXF/LST)          ← Welt A: STEP-Kanten (OCCT, eigener Prozess)
   │                                           ← Welt B: Formeln aus Eingaben (Teile ohne STEP, nach Editor-Änderung)
   ▼
Schneidweg je Kontur/Ende  (schneidweg, endkontur, durchdringung, step_geometrie._kantenlaenge)
   ▼
Konturklassen klein/mittel/groß (Hüllmaß gegen Wand × Faktor der Maschine)
   ▼
Stangenoptimierung / Nesting (optimierung.optimiere, nesting)  → Stangen, gemeinsame Schnitte, Rest
   ▼
Laserzeit (rechnen.schneidzeit, dynamik, schneidfolge)  → 7 Zeitarten (zeitbild)
   ▼
Kostenarten (rechnen.kalkulation): Material, Laser, Gas, Gewinde (€/Stück), Rüsten, Stangenwechsel,
   Arbeitsschritte, Zusatzarbeiten, Qualität, Fremdleistung, Zukauf, Programmierung, Fracht
   ▼
Herstell → Selbst → Gewinn (nicht auf Zukauf/Blech) → Preis → Regeln, Mindestpreis, Rabatt, Rundung
   ▼
Staffeln: jede Menge eigener Lauf (staffeln.rechnen_alle), Alternativen eigene Kalkulation
```

## 2. Rechenmodule (ohne Oberfläche)

| Bereich | Modul | Verfahren / Klasse | Wichtigste Eingaben | Sonderfälle |
|---|---|---|---|---|
| STEP lesen/heilen | `step_geometrie`, `step_heilung`, `step_lesecache` | OCCT, ShapeFix ≤ 1 mm, Nähen 0,01 mm (N) | Datei, Einheit | Meter-STEP, kaputte Körper („x von n nicht lesbar“) |
| Achse/Querschnitt/Wand | `step_abwicklungskern`, `_profil_messen_kern` | analytische Flächen, 3 Schnitte (E/N) | B-Rep | Freiform, Oval, offene Profile, Biegerohr |
| Schneidweg aus STEP | `_kantenlaenge`, `_schneidweg_bilanz` | Σ Kantenlängen, Bilanz 0,01 mm (K) | Kanten | Ellipsen (AA-01 behoben) |
| Schneidweg aus Formeln | `schneidweg`, `endkontur`, `durchdringung` | Ramanujan, Integration 720 Schritte ≤ 0,002 mm (E/N) | Profil, Maße, Winkel | Radius-Kastenrohr (AA-02 behoben) |
| Schneidfolge/Abfall | `schneidfolge` | Züge, Trennschnitte, Mikrostege je eigener Einstich | Netz | Regel 30.11.2026 |
| Stangenoptimierung | `optimierung` (Cython) | First/Best Fit, Muster + Simplex, exaktes Branch & Bound mit deterministischen Grenzen (E) | Teile, Stangenlänge, Endbeschnitt, Greiferrest, Teileabstand | gemeinsamer Schnitt nur gerade Enden; Gehrung mit Abstand; kein Restelager |
| Nesting/Lieferlängen | `nesting`, `nesting_abwicklung`, `nesting_vergleich` | Strategien, unabhängige Prüfung `nesting.pruefe` | Lieferlängen, Reste | Zuschnitt 12 m |
| Laserzeit | `rechnen.schneidzeit`, `dynamik`, `zeitbild` | Weg/Vorschub je Klasse + Einstiche + Leerwege (E) | Schneiddaten (interpoliert nach Wand), Maschinendynamik | Schneidzeit von Hand ersetzt brutto |
| Gewinde/Bohren-Zeiten | `gewinde` | Formel je Verfahren, Werkstofffaktor | Gewindeliste | Preis nur €/Stück, Zeit nur für Planung/Nachkalk |
| Kalkulation | `rechnen._kalkulation` | Kostenarten, Zuschläge, Gewinnstaffel (E) | Positionsfelder, Einstellungen, Stammdaten | Musterteile, Mindestpreis, Skonto, Rundung zentral |
| Staffeln | `staffeln`, `staffel_*` | je Menge eigener Lauf | Stufen | Staffel als Einzelangebot (C-2026-005) |
| Fracht/Packen | `fracht*`, `packkern` | Zonen/PLZ-Tarife, Packplan (nie Rohr in Rohr) | Gewichte, Maße | Überlänge mit Hinweis |
| Blech-/Dreh-Fräs-Richtpreis | `blech*`, `drehfraes*` | Richtwerttabellen | Fläche, Werkstoff | nur Richtpreis, überschreibbar |
| Schweißbaugruppe | `bg_*`, `baugruppe` | Nahtlängen, Zeiten, Faktoren | Nähte, Verfahren | Unterbaugruppen ohne Naht |
| Fertigbarkeit | `fertigbarkeit`, `dfm` | Regeln mit Grenzwerten | Geometrie | AA-04 Grenzwerte vereinheitlicht |

## 3. Parameter (Material, Maschine, Toleranzen, Rundung)

- **Materialwerte**: Profile (Querschnitt, kg/m), Werkstoffe (Dichte, Preis/t, Teuerung, CO₂), Preise je Abmessung mit
  Verlauf (`preise`, `preis_verlauf`), Lieferlängen, Oberflächen-Aufpreis. Tabelle in `KALKULATION_FORMELN.md`.
- **Maschinenparameter**: Tabelle `maschinen` (Rüstzeit, Zeit je Kontur, Einstechzeit, Dynamik, Konturklassen-Faktoren,
  Stundensatz) und `schneiddaten` (Vorschub je Werkstoff/Wand, Gas). Interpolation zwischen Wandstärken; Wand über der
  Tabelle → Hinweis statt Wert.
- **Toleranzen** (belegt im Code): Heilung ≤ 1 mm, Nähen 0,01 mm, Schneidweg-Bilanz 0,01 mm, Gegenprobe STEP ↔ Editor
  0,1 mm Linienabstand, Durchdringung ≤ 0,002 mm, Schneidweg/Konturklasse gespeichert auf 0,1 mm, Anzeige-Ausdünnung
  0,05 mm. Alle 171 benannten Toleranzen stehen im erzeugten [Toleranzregister](TOLERANZEN.md) (M1.5); der Test
  `test_toleranzregister.py` hält es aktuell.
- **Rundung**: ohne Zwischenrundung gerechnet, gerundet werden Preis je Teil (Einstellung) und die Anzeige; Summen =
  Σ gerundeter Preis × Stück.
- **Leere Felder** rechnen nie mit erfundenen Werten (0, Vorgabe oder „nicht berücksichtigt“ mit Hinweis).

## 4. Reproduzierbarkeit (Ist)

- Kalkulation bitgleich bei Wiederholung und mit leeren Merkern (`test_regression_ergebnisse`), 1.320 parallele
  Rechnungen ohne Abweichung (Software-Audit 26.11.).
- Stangenoptimierung mit deterministischen Grenzen (Knoten/Runden statt Zeitbudget, AA-06 behoben).
- STEP-Messung lageunabhängig und reproduzierbar (Drehprobe); Ergebnis-Cache-Schlüssel = SHA-256 Datei +
  Programmversion + Einstellungen.
- Optimierungen am Code nur bitgleich (AGENTS.md Abschnitt 3); Referenzwerte nur mit fachlicher Begründung neu.

## 5. Abhängigkeiten, die die Zielarchitektur beachten muss

1. Die Kalkulation liest **nur Positionsfelder** und Stammdaten; sie braucht weder Qt noch OCCT
   (`test_architektur_2611`). Sie kann deshalb als eigenständige Engine-Bibliothek gekapselt werden.
2. Die STEP-Messung läuft **immer im eigenen Prozess** (Absturzschutz, Speichergrenze); Übergabe als JSON.
3. Die Engine greift nicht selbst auf die Datenbank zu: `rechnen.kalkulation(kopf, positionen, ergebnis, k, tabellen,
   einstellungen)` bekommt die Stammdaten als Abbild (`Datenbank.tabellen()`, neu gebaut, wenn der Zähler
   `stammdaten_stand` steigt). Gespeichert wird aber nicht, **welcher** Stand für eine Kalkulation benutzt wurde; für
   unveränderliche Angebote gibt es Festschreiben (`preisbasis`/`freigabe`), aber keinen Stempel je Rechnung (Lücke G-06).
   Der Stempel lässt sich deshalb ohne Umbau der Engine ergänzen: Prüfsumme über das übergebene Abbild.
4. Merker (`rechenmerker`, `_KALK_MERK`, Angebots-Cache) sind reine Beschleuniger; Ergebnisse dürfen nie von ihnen abhängen.
