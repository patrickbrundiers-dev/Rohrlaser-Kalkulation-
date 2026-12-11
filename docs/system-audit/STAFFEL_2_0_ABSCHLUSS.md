# C-2026-010 Staffelberechnung 2.0 – Abschlussbericht (Pakete B–F)

Stand 11.12.2026. Grundlage: Paket A (`STAFFEL_2_0_PAKET_A.md`), Freigabe Patrick 11.12. 15:56 UTC
„Alle Empfehlungen freigeben“ (B–F nach Plan, E nur Tests). Kein Schema geändert.

## Ergebnis in einem Satz

Die Staffel-Anzeige ist bei 100 Stufen zwölfmal schneller (1,31 s → 0,11 s je Anzeige), ein voller Lauf ein
Viertel schneller (5,07 s → 3,87 s), der Reiter Staffeln und das Stufenfenster sind übersichtlicher – und jedes
Rechenergebnis ist bitgleich wie vorher (56 von 56 Fingerabdrücken gleich).

## Pakete und PRs

| Paket | Inhalt | PR |
|---|---|---|
| D Rechenweg | R-01 Eingabeprüfung ohne kubischen Aufwand (`bis_wirksam`/`fehler` mit sortierter Liste), R-03 Prüfsumme je Stufe einmal; R-02 bewusst nicht (siehe unten) | #880 |
| B Hauptansicht | Kennzahlenkopf, Spalten € je Einheit/Selbstkosten/Gewinn/Marge, Tabelle wächst mit, Kostenmatrix ab 9 Stufen Stufe 1 + markierte, Kurve ohne Überlappung + Tooltip, ein Gewinn-Begriff, Knopf rechnet nur Veraltetes (Menü „Alle Stufen neu rechnen“), Zustand je Stufe | #884 |
| C Stufenfenster | Kalkulationswerte an einem Ort (Reiter Einstellungen), Knöpfe „Speichern und schließen / Speichern und rechnen / Abbrechen“, Mengenfehler sofort an der Zelle | #885 |
| E Preisschicht | nur Tests: Nebenkosten pauschal, Mindestpreis der Stufe, Mindestmarge, gestaffelter Gewinn, Cent-Gegenprobe | #886 |
| F Last/Abschluss | PDF wartet auf laufenden Hintergrundlauf statt doppelt zu rechnen; Last-, Abbruch- und Dauertest; dieser Bericht | #887 |

Vorher/Nachher-Bilder: Paket B https://claude.ai/artifact/9NoWwy2vsBWCLTatie1UWK,
Paket C https://claude.ai/artifact/7dVBCN8VPHPMic8BCzYjGV.

## Messung vorher/nachher (Angebot S, 5 Positionen; Median aus 3 Läufen)

Gleiche Skripte wie Paket A (`/mnt/project-files/staffel-2-0/audit_rechnen.py`), main 0.9.692 gegen D+B+C+E+F
zusammen.

| Messung | vorher | nachher |
|---|---|---|
| 20 Stufen Anzeige | 0,021 s | 0,012 s |
| 20 Stufen × 2 Zeilen Anzeige | 0,048 s | 0,022 s |
| 50 Stufen Anzeige | 0,188 s | 0,034 s |
| 100 Stufen Anzeige | 1,314 s | 0,110 s |
| 100 Stufen Menge einer Stufe geändert | 1,365 s | 0,121 s |
| 50 Stufen Lauf kalt | 1,385 s | 1,165 s |
| 100 Stufen Lauf kalt | 5,074 s | 3,873 s |
| 1/5/20 Stufen Lauf kalt | 0,017/0,071/0,338 s | 0,018/0,076/0,339 s (Messrauschen) |

Die Anzeige läuft je Änderung im Oberflächenfaden; bei vielen Stufen war sie der spürbare Teil.

Fingerabdrücke (blake2b über alle Staffelzeilen): 56 von 56 Messungen gleich, dazu der Szenario-Abdruck aus
Paket D (1/5/20/50/100 Stufen, 2 Sätze, Sonderwerte, 10 Fehlerpfade, Satz, Mindestpreis) alt = neu.

## Last- und Dauertests

- PDF während eines laufenden Hintergrundlaufs: der Vordergrund wartet, alle Mengenläufe nur im Hintergrund
  (vorher: kalkulation 5× und optimieren 4× doppelt, Berechnungslandkarte des Rechenkern-Threads).
- Abbruch: Zustand „VERALTET – Berechnung abgebrochen“ je Stufe, nichts Halbes gespeichert, nächster Lauf normal.
- Dauerlauf 500 zufällige Änderungen (Menge, Gewinn der Stufe, Stückzahl, Rabatt; abwechselnd Hintergrund und
  PDF): nie veraltet, 21 Stichproben bitgleich mit einer frischen Rechnung ohne Zwischenspeicher. In der Testreihe
  läuft er mit 20 Schritten (`tests/test_staffel_2_0_last.py 500` für die volle Abnahme, ~18 min).

## Bewusst nicht geändert

- **R-02 Überinvalidierung durch Positionstexte**: Artikelnummer geht über `gravur_artikel` in die Schnittzeit und
  über `teil_gleich_schluessel` in die Programmierung, Bezeichnung/Bemerkung über Arbeitsgang-Regeln (Stichwort,
  z. B. „verzinkt“) und in die Ergebnistexte. Die Neuberechnung ist richtig.
- **Festschreiben nach dem PDF macht alle Stufen veraltet**: Die Eingaben ändern sich wirklich (Regeln und
  Einstellungen kommen danach aus dem Snapshot, `rechnen.preisbasis_anwenden`). Im Beispiel waren die Preise
  danach gleich; eine allgemeine Gleichheit lässt sich nicht zeigen, deshalb bleibt die Neuberechnung (Hinweis an
  den Rechenkern-Thread).
- **Gravur-Platzhalter {Nr}/{Stück}**: geprüft, Schnittzeit-Teilen über Stufen gleich wie einzeln.
- Preisschicht: 0,04 s für 500 Preisläufe – keine Optimierung, nur Tests (E).

## Tests

Neu in `tests/alle.py`: `test_staffel_2_0_rechnen.py` (D), `test_staffel_2_0_ansicht.py` (B),
`test_staffel_2_0_fenster.py` (C), `test_staffel_2_0_preisschicht.py` (E), `test_staffel_2_0_last.py` (F).
Alle Staffeltests, `test_anleitung`, `test_layout_rundgang` (Leiste bei 1280 px), `test_fenster_stabilitaet` grün.
