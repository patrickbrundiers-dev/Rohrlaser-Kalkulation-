# IF-1 Desktop ↔ STEP-Engine – Version 1.0

| | |
|---|---|
| Seiten | Desktop (`angebot_fenster._messen`, `step_einstellungen`, `step_viewer`, `step_export`) ↔ `STEP-Import.exe` (`step_messung/step_start.py` → `step_messen.main`) |
| Transport | eigener Prozess je Lauf (`QProcess`), Argumente auf der Kommandozeile, Fortschritt auf stdout, Ergebnis in Dateien |
| Ergebnisformat | `step_messung/step_ergebnis.py`, `SCHEMA_VERSION` = 1.32 (Änderungsliste dort) |

## Aufruf

`STEP-Import.exe [Optionen] PFADE…` – wichtigste Optionen (vollständig: `step_messen.main`):

| Option | Bedeutung |
|---|---|
| `--ausgabe DATEI` (Pflicht) | Textdatei mit den Messwerten |
| `--json DATEI` | Ergebnis zusätzlich im versionierten JSON-Format |
| `--netze ORDNER` | Dreiecksnetze der 3D-Ansicht (JSON je Teil); `--netze-fein`, `--netze-kanten`, `--netze-linien` |
| `--liste DATEI` | ein STEP-Pfad je Zeile |
| `--zeitlimit S` | Sekunden je Körper (Desktop: Einstellung `step_zeitlimit`, Vorgabe 600) |
| `--prozesse N` | Messprozesse (0 = automatisch) |
| `--cache ORDNER`, `--cache-mb`, `--lesecache`, `--kennung VERSION` | Ergebnis- und Lese-Zwischenspeicher (Schlüssel: SHA-256 Datei + Kennung + Einstellungen) |
| `--abwicklungskern aus/vergleich/an`, `--enden …`, `--normteile-voll` | Messverfahren |
| `--flachstahl-bis`, `--flach-laenge`, `--gekantet-anteil`, `--naht-spalt`, `--null-aufmass` | Grenzwerte aus den Einstellungen |
| `--koerper N`, `--aufteilen N`, `--aufteilen-an`, `--stege`, `--virtuell` | Sonderläufe (ein Körper, Trennen an Muttern, Stege) |
| `--zwischenstand S` | Teilergebnis in Abständen schreiben |
| `--vorschau …` | sofortige 3D-Vorschau ohne Messmodule (`step_vorschau3d`) |

## Ausgaben auf stdout (zeilenweise)

| Zeile | Bedeutung |
|---|---|
| `[n/m] Dateiname` | Fortschritt je Datei (auch „aus dem Zwischenspeicher“) |
| `{…}` | Teilergebnis je Körper (Messung mit Zeitlimit) |
| `ZWISCHENSTAND` | Teilergebnis in `--ausgabe` geschrieben |
| `ZEITEN {json}` | Tempo-Protokoll (Gesamtdauer, langsamste Körper) |
| stderr | Meldungen, z. B. „nicht übertragbar entfernt“ |

## Rückgabewert

0 = alle Dateien gemessen; 1 = mindestens eine Datei mit Fehler (Ergebnis der übrigen liegt vor). Andere Werte
(Absturz) meldet der Desktop als Fehler; eine halb geschriebene Zeile wird verworfen (`_teilergebnis`).

## Regeln

- Die Engine liest STEP-Dateien nur, sie verändert sie nie. Netzschutz aktiv (`step_netz`) vor jeder Messung.
- Nicht Gemessenes ist `null`, nie 0; der Grund steht in `warnungen` (Regel aus `step_ergebnis.py`).
- Neue Felder im Ergebnis nur verträglich (zweite Stelle von `SCHEMA_VERSION`); der Desktop übergeht unbekannte Felder.

## Geplant (M5)

Fehlercodes je Datei im Ergebnis, Speichergrenze je Prozess, Zeitlimit je Datei.
