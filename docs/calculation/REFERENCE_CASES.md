# Referenzfälle (M0, Schritt 3)

Vor jeder Ablösung eines Rechenteils müssen Alt und Neu mit identischen Eingaben dieselben Ergebnisse liefern
(Auftrag Abschnitt 6). Diese Fälle gibt es heute schon im Repository; sie bilden die **Referenzbasis** für die
Next-Generation-Arbeit. Lauf in M0 (Container, PostgreSQL 16, `tests/alle.py --nur …`), alle grün:

| Test | Dauer [M0] | Ergebnis |
|---|---:|---|
| `test_referenz_kalkulation.py` | 3,3 s | grün |
| `test_referenz_konturen.py` | 9,1 s | grün |
| `test_regression_ergebnisse.py` | 8,5 s | grün |
| `test_step_regression.py` | 19,4 s | grün |

## 1. Bestand

| Satz | Inhalt | Sollwerte | Datei |
|---|---|---|---|
| R1 Referenzaufträge (12) | Rundrohr mit Bohrungen, Vierkant mit Ausschnitten, Rechteck mit Langlöchern, Schrägschnitte, Gewinde/Senkungen, Markierung, mehrere Teile je Stange, gemeinsamer Schnitt, Reststücke, Wandstärken (Interpolation), Losgrößen 1/10/100, Fremdleistung mit Mindestbetrag; Grenzfälle: Teil > Stange, fehlende Schneiddaten, Wand über Tabelle | **von Hand nachgerechnet** (nicht mit Programmfunktionen), Toleranz 1e-6 | `tests/test_referenz_kalkulation.py` |
| R2 Regressionsangebote (20) | 8 Abnahme-Angebote ABN-01…08 (Geländer, Gestell, Edelstahl, Gehrungen, zu lange Teile …), 3 Konturrohre REG-K1…K3 auf Maschinen mit Dynamik, je mit Staffel 1/10/100 | gespeicherter Stand, 6 Nachkommastellen, je Angebot zweimal (mit leeren Merkern) | `tests/daten/regression_ergebnisse.json` |
| R3 Konturen | Schnittlängen Referenzkonturen | Sollwerte | `tests/daten/referenz_konturen_soll.json` |
| R4 STEP-Regression (8 STEP) | RE/RR Freiform, gedreht, QR 45°, Merkmale, Langlöcher, Flachstahl mit Senkungen, Rahmen 4 × RE Gehrung | Fingerabdruck der Messung | `tests/step_regression/`, `tests/daten/step_import_fingerabdruck.json` |
| R5 STEP-Referenz (18 Dateien) | Profile, Enden, Bohrungen | Sollwerte je Datei | `tests/step_referenz/` |
| R6 Geometrie-Katalog | Katalog aller Geometriefälle mit Rundreise Editor → STEP → Messung, hält das Sammel-Release an | `tests/daten/geometrie_katalog.json`, `katalog_wache_basis.json` | `tests/test_katalog_wache.py` (LANGSAM) |
| R7 Abwicklungskern | Sollwerte Abwicklung | `tests/daten/abwicklungskern_soll.json` | – |
| R8 Packkern | Fingerabdruck Packplan | `tests/daten/packkern_fingerabdruck.txt` | – |
| R9 Prüf-STEPs gesamt | 202 STEP-Dateien unter `tests/` (alle synthetisch aus OCCT erzeugt) | je Test | – |

## 2. Lücke: echte Praxisfälle

Alle Referenzen sind synthetisch oder von Hand gerechnet. **Es fehlen bestätigte Angebote aus dem Betrieb**
(Lückenregister „Braucht Patrick“: 10–20 typische STEPs + 5 bestätigte Angebote, offen seit 13.11.2026).
Ohne sie lässt sich „fachlich richtig“ nur gegen die eigene Formel prüfen, nicht gegen die Praxis.

## 3. Vorschlag Referenzsatz Next Generation (M1/M4)

| Stufe | Inhalt | Wer |
|---|---|---|
| RS-1 | R1–R8 unverändert als „Golden Master“ eingefroren: Prüfsumme je Solldatei und Verlauf mit Programm, Schema und Grund in `tests/daten/referenz_stempel.json` (Test `test_referenz_stempel.py`, erledigt M1.4) | Claude, M1 |
| RS-2 | Längenbilanz Welt A ↔ Welt B für jeden Katalogfall (gleiches Teil aus STEP und aus Formeln, Abweichung dokumentiert) | Claude, M4 |
| RS-3 | 10–20 anonymisierte Praxis-STEPs + 5 bestätigte Angebote als nicht eingecheckter Prüfsatz am PC (Kunden-STEPs nie ins Repository), Werkzeug `werkzeuge/pruefsammlung.py` | Patrick liefert, Claude wertet aus |
| RS-4 | Mehrplatz-Referenz: dieselbe Angebotsfolge von 10/25/50 simulierten Plätzen, Ergebnis = Einzelplatz | Claude, M8 |
