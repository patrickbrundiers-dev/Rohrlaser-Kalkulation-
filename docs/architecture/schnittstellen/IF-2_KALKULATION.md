# IF-2 Anwendung ↔ Kalkulations-Engine – Version 1.0

| Funktion | Zweck |
|---|---|
| `rechnen.optimieren(kopf, positionen, k, tabellen=None, einst=None, auto=False, fortschritt=None, frueher=None)` | Stangenoptimierung/Nesting je Profilgruppe → Ergebnis (Stangen, Belegung, gemeinsame Schnitte) |
| `rechnen.kalkulation(kopf, positionen, ergebnis, k, tabellen, einstellungen)` | Kostenarten, Preise je Position und Angebot; mit gestaffeltem Gewinn zweistufig |
| `rechnen.schneidzeit(p, kopf, wand, tabellen, k=None)` | Laserzeit einer Position |
| `staffeln.rechnen_alle(kopf, positionen, stufen, k, tabellen, einst, …)` | jede Staffel als eigener Lauf |
| `optimierung.optimiere(g)` | exakte Stangenbelegung einer Gruppe (Cython) |

Eingaben: `kopf`/`positionen` = Felder des Angebots (dict), `k` = Kalkulationsvorgaben, `tabellen`/`einstellungen` =
Stammdaten-Abbild aus `Datenbank.tabellen()`. Die Engine importiert weder Qt noch OpenCascade und greift nicht auf die
Datenbank zu (`test_architektur_2611`). Ergebnisse sind bitgleich reproduzierbar (`test_regression_ergebnisse`).

Geplant (M4): Datenklassen für Ein- und Ausgabe über Adapter (bitgleich), Prüfsumme des Stammdaten-Abbilds und
Engine-Version als Stempel im Ergebnis.
