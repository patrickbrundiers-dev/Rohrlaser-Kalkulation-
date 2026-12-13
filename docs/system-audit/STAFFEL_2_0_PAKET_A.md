# Staffelberechnung 2.0 – Paket A: Audit und Baseline (C-2026-010)

Stand: `main` a3ae9f6 (Merge #872), Programm 0.9.692, Schema 113, 11.12.2026. Keine Programmänderung.
Auftrag: [C-2026-010](../entwicklung/KI_AUFTRAEGE/CLAUDE/C-2026-010_Staffelberechnung_2_0.md).
Bildbericht mit Bildschirmfotos: https://claude.ai/artifact/UJZUSMFz9jZ8VULumnK8m3

**Ergebnis:** Der Rechenweg der Staffel ist sauber (je Stufe genau eine Optimierung und Kalkulation, Schnittzeiten
geteilt, keine Datenbankzugriffe, warm = kalt bitgleich, Anzeige rechnet nichts neu). Bremse bei vielen Stufen ist die
Eingabeprüfung `staffeln.fehler` → `bis_wirksam` (kubisch). Die Oberfläche zeigt Stückpreis, Marge und Selbstkosten erst
in einer breiten Kostenmatrix; die Stufentabelle ist zu niedrig.

## 1. Ausgangsstand

- Offene PRs mit Bezug: #875/#876 (Algorithmus 2.0, ändern Schneidwege und Preise → Baseline nach Merge neu messen),
  #873 Rahmengenerator (ändert `angebot_fenster.py`), #877.
- Abgrenzung mit Thread „Unnötige Berechnungen vermeiden“ (C-2026-009): Staffelpfad hier; `rechnen.optimieren/kalkulation`,
  Merker und Leerlaufrechnungen der Angebotsseite dort.
- C-2026-005 P1–P6-G und C-2026-008 (Transaktion, Versionsprüfung) vorhanden, werden nicht neu gebaut.
- Alle 20 Staffeltests grün (`tests/alle.py --nur staffel`, 59 s). 20-Stufen-Messlauf aus `test_staffel_p6_abnahme`
  reproduziert: Mengenlauf 0,65 s (damals 0,69), Anzeige 0,051 s (0,049), Vergleich 0,004 s, Einzelangebot 0,68 s (0,72).

## 2. Baseline

Ohne Oberfläche, PostgreSQL, Testangebote aus `tests/testangebote_gross.py` (S = 5, M = 50 Positionen), je Stufe eine
Mengenzeile Pos. 10 mit 10·n Stück. Median aus 3 Läufen, ein Prozess, Cloud-Rechner (Linux, Python 3.13).

| Szenario | Lauf kalt | Lauf warm | Anzeige (ohne Lauf) | 1 Menge geändert | RAM |
|---|---:|---:|---:|---:|---:|
| S · 1 Stufe | 0,017 s | 0,007 s | 0,004 s | 0,007 s | 80 MB |
| S · 5 Stufen | 0,071 s | 0,024 s | 0,005 s | 0,008 s | 80 MB |
| S · 20 Stufen | 0,338 s | 0,131 s | 0,021 s | 0,024 s | 83 MB |
| S · 20 Stufen × 2 Zeilen | 0,428 s | 0,189 s | 0,048 s | 0,057 s | 87 MB |
| S · 50 Stufen | 1,385 s | 1,139 s | 0,188 s | 0,191 s | 107 MB |
| S · 100 Stufen | 5,074 s | 3,905 s | 1,314 s | 1,365 s | 148 MB |
| M · 20 Stufen | 0,970 s | 0,314 s | 0,022 s | 0,034 s | 316 MB |
| M · 20 Stufen, Sonderwerte | 0,938 s | 0,320 s | 0,022 s | 0,035 s | 316 MB |

Bitgleich in allen Szenarien: warm = kalt, Anzeige = Lauf (repr-Fingerabdruck).

Zähler je Mengenlauf (S, 20 Stufen): optimieren 20, kalkulation 20, Schnittzeit gerechnet/geteilt 24/76, schnittschema 20,
lauf_kennung 60 (3 je Stufe), `_bepreisen` normal/neutral 20/20, `preise_anwenden` 100 (5 je Mengenzeile), `fehler` 100,
Datenbankanweisungen 0. Schnittzeit wird nur bei Positionen mit Restmasse auf der Stange (`_rest_mm`, liest
`dynamik`) je Stufe neu gerechnet: fachlich richtig.

Anteil `fehler()` am Lauf (ohne Profiler gemessen): 5 Stufen 0 %, 20 Stufen 4 %, 50 Stufen 13 %, 100 Stufen 26 %
(1,26 s); an der Anzeige bei 100 Stufen 96 %.

## 3. Berechnungslandkarte (Fenster, Beispielangebot, 20 Stufen)

| Auslöser | Rechnet | Bewertung |
|---|---|---|
| Reiter Staffeln, Unterreiter, anderer Reiter und zurück, Sortieren, Markieren | nichts | erfüllt Ziel 5 |
| Stufenfenster öffnen, alle Reiter | nichts (liest gespeicherten Lauf) | gut |
| Vergleich, Staffelkurve | nichts | gut |
| Knopf „Staffelpreise rechnen“ (`rechnen(alle=True)`) | alle Stufen neu, auch aktuelle; `_gemeinsam` 4× | nur veraltete, „alle neu“ als Zusatz |
| Menge einer Stufe ändern (Hintergrundlauf) | 1 Stufe; dazu `_gemeinsam` 12×, `veraltet` 5×, `kennung` 3×, Anzeige 3× | richtig begrenzt, Prüfsummen mehrfach |
| Bezeichnung einer Position ändern | alle 20 Stufen neu | Überinvalidierung |
| Angebot öffnen / neu laden (Hauptangebot) | `_rechnung` 4–6×, `kalkulation` 4–5× | Thread „Unnötige Berechnungen“ |
| Angebots-PDF | nur veraltete Stufen vorher | richtig |
| Einzelangebot erstellen | 1 Stufe | richtig |

Invalidierung (von 20 Stufen veraltet): Bezeichnung/Artikelnummer/Bemerkung der Position 20 (soll: 0 bzw. prüfen),
Länge 20, Stangenlänge 20, Gewinn einer Stufe 1, Kopf-Texte (Bemerkung, Lieferzeit, Kundenreferenz, Ansprechpartner) 0,
Bezeichnung der Stufe 0, Ansichts-Einstellung 0.

## 4. Befunde Rechnen

- **R-01 (hoch)** Eingabeprüfung kubisch: `preise_anwenden` ruft `fehler()` je Mengenzeile 5×, `fehler()` ruft
  `bis_wirksam()` für jede andere Stufe, das wieder alle Stufen durchsucht (100 Stufen: 50.500 Aufrufe). Die Anzeige läuft
  je Änderung 3× im Bedienfaden: bei 100 Stufen rund 4 s Stocken je Eingabe, bei 50 rund 0,6 s. Vorschlag: Prüfung einmal
  je Mengenzeile und Lauf, Mengenbereiche je Schlüssel vorbereitet; reine Prüfung ohne Gleitkomma, bitgleich.
- **R-02 (mittel)** Überinvalidierung durch reine Texte der Position. Vorschlag: Feldzugriffe verfolgen (wie
  `test_rechenkern_2411`), nur nachweislich ungelesene Felder aus dem Lauf-Fingerabdruck nehmen, Texte der Ergebniszeile
  beim Übernehmen nachführen; neue Felder invalidieren weiter; `test_staffel_pruefsumme` erweitern.
- **R-03 (niedrig)** Prüfsummen mehrfach je Lauf und Änderung (XL: ~0,13 s je Änderung). Lokal einmal vorbereiten.
- **R-04 (Info)** Preisbildung normal + neutral kostet 0,04 s für 500 Preisläufe: keine Optimierung, Paket E nur Tests.
- **R-05 (Info)** Schnittzeit-Teilen wirkt (M · 20: 69 gerechnet, 931 geteilt).
- **R-06 (Info)** Veraltete Stufen zeigen nie alte Preise; Angebots-PDF rechnet vorher.

## 5. Befunde Oberfläche

- **U-01** Stufentabelle zu niedrig (4 Zeilen bei 1920 × 1080, 2 bei 1280 × 720).
- **U-02** Stufentabelle nur mit „Netto gesamt“: kein Einheitspreis, keine Selbstkosten, kein Gewinn, keine Marge.
- **U-03** Kostenmatrix mit 2 Spalten je Stufe (20 Stufen = 40 Spalten).
- **U-04** Staffelkurve: Beschriftungen und Achse überlappen ab ~10 Stufen.
- **U-05** Zwei Gewinn-Begriffe für dieselbe Stufe (Kostenmatrix ohne, Vergleich/Fußzeile mit Anhebung auf Mindestpreis).
- **U-06** Kein Kennzahlenkopf, Zustand nur als Textzeile.
- **U-07** Kalkulationswerte im Stufenfenster an zwei Orten (Angebotsdaten › Kalkulation und Einstellungen).
- **U-08** „OK“ vs. „Übernehmen und rechnen“ nur im Tooltip unterschieden; „Staffelpreise rechnen“ rechnet immer alle.
- **U-09** Mengenfehler erst nach dem Speichern sichtbar.
- **U-10** Kein Zustand „wird gerechnet“/„abgebrochen“ je Stufe.
- Nebenbefund (nicht Staffel): Hell → Dunkel im laufenden Fenster lässt Tabellenzeilen hell auf hell (nur im Testlauf).

## 6. Plan B–F (Freigabe offen)

1. **D – Rechenweg** (zuerst): R-01, R-02, R-03. Ziel: alle Staffelzeilen bitgleich; Anzeige 100 Stufen < 0,1 s;
   Textänderung an der Position rechnet 0 Stufen neu, Längenänderung alle.
2. **B – Hauptansicht**: U-01 bis U-06, U-08 (Knopf), U-10; Spaltenwahl über die Infrastruktur „Angebotsspalten“.
3. **C – Stufenfenster**: U-07, U-08 (Fenster), U-09; Transaktion und Herkunft/Übernahme unverändert.
4. **E – Preisschicht absichern**: nur Tests (Mindestpreis, Mindestmarge, Gewinnstaffel, Nebenkosten-Aufteilung, Cent-Gegenprobe).
5. **F – Last, Abschluss**: Benchmarks 1–100 vorher/nachher, Dauerlauf, Abbruch/Parallel, Bilder, Abschlussbericht.

Keine Schemaänderung nötig. Keine Formel, Rundung oder Preisregel wird geändert. Parallelisierung entfällt.

Messskripte und Rohdaten: Projektordner `staffel-2-0/` (audit_rechnen.py, audit_ui.py, baseline.json).
