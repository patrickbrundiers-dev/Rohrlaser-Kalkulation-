# STEP-Import-Dialog modernisieren – Abschlussbericht (Paket S10, 18.12.2026)

Plan und Vorher/Nachher-Bilder: https://claude.ai/artifact/1Eh6RD4AwHwkB5F7qBGND3. Freigabe Patrick 16.12.2026
16:09 UTC („Alles wie empfohlen“: E1–E8 Ja, S0/S1 sofort, S2–S10 nach UI 3.0 U2 ohne Zwischenfragen, Merge über die
Merge-Reihe). Ein Update oder Release ist **nicht** freigegeben.

Messung, Erkennung, Konturen, Positionen, Preise und Zeiten sind in keinem Paket verändert: der Fingerabdruck-Test aus
S0 (`tests/test_step_import_fingerabdruck.py`, 7 Prüf-STEPs, Vorgaben und Bedienung) läuft in jedem PR und ist
bitgleich. STEP-Dateien mit mehreren Teilen werden weiterhin nie automatisch ein Satz (Vorgabe Einzelteile).

## Pakete

| Paket | PR | Inhalt |
| --- | --- | --- |
| S0 Messbasis | 942 (gemergt) | Fingerabdruck-Test bitgleich, Foto-Werkzeug `werkzeuge/step_import_fotos.py` |
| S1 Modell ohne Qt | 967 (gemergt 0.9.753) | `step_pruef_modell.py`, Prüfdialog behält alle Namen |
| S2 Kopf | 969 (gemergt 0.9.758) | Statuschips der Erkennung, Aufgabenband „Offene Punkte“ |
| S5 Mehrfachauswahl | 972 (gemergt 0.9.782) | Auswahlleiste ab zwei markierten Teilen |
| S6 Fuß | 975 (gemergt 0.9.783) | Zusammenfassung, ein Knopf „Übernehmen ▾“ |
| S3 Ruhige Teileliste | 994 (gemergt 0.9.792) | Werte als Text, Auswahl erst beim Klick/F2, Bauart im Gruppenkopf, Datei-Sprung, Spalten ▾ |
| S4 Detailbereich | 996 (gemergt 0.9.793) | Reiter 3D, Details, Merkmale, Herkunft |
| S7 Startfenster | 997 (0.9.794) | Moduswahl und Übersicht vor dem Messen in einem Fenster |
| S8 Nebenfenster | 999 (0.9.795) | Zukaufteile, Positionen in 3D, Importanalyse, Klassifizierung, Schnellkalkulation wie der Prüfdialog |
| S9 Importbericht | 1000 (0.9.796) | Ergebnisfenster mit Kennzahlen, Sprung zur Position, „Text kopieren“ |
| S10 Abschluss | 1001 (0.9.797) | Grenzen gesenkt, Register nachgezogen, Farben auf Designwerte, Bericht |

## Kennzahlen

| Kennzahl | vorher | nachher |
| --- | --- | --- |
| Prüfdialog 300 Teile / 150 Dateien: Liste füllen | 3,6 s | 0,9 s |
| Prüfdialog 300 Teile: Aufbau gesamt (Container) | 7,6 s | 2,4 s |
| Eingabefelder je Zeile (setItemWidget) | bis 4 je Teil (800 bei 300 Teilen) | 0 (Feld erst beim Klick) |
| Fenster beim Start eines großen Imports | 2 (Moduswahl, Übersicht) | 1 (Startfenster) |
| Feste Farbwerte (test_ui_obergrenzen) | 716 | 702 |
| Eigene Stylesheets | 183 | 182 |
| Dateien mit Seitenkopf / DetailPanel (Untergrenzen) | 4 / 2 | 5 / 3 |
| Import-Fenster im Fensterregister „geprüft“ | 3 von 7 | 8 von 8 (mit Importbericht) |

## Schutzregeln (geprüft je Paket)

- Bitgleich: Fingerabdruck-Test grün in jedem PR.
- Kein Code in Messung, Erkennung oder Konturen; 3D zeigt die STEP wie bisher.
- 1366 × 768: Fotos je Paket in der Fenstergröße 1350 × 720 (hell und dunkel), ohne Querrollen.
- Kein `QMenu.addSection`; Enter schließt kein Fenster (Knopfleisten ohne Vorgabeknopf); Mausrad verstellt keine
  Werte; Kürzel F2, F8, Leertaste, Strg+Eingabe bleiben.
- Gelernte Werte (Art, Profil, Zukauf je Kunde) werden gleich gelesen und gemerkt (volle Testsuite in der CI grün).

## Offen / bewusst nicht gemacht

- Fortschrittsfenster der Messung (QProgressDialog) ist unverändert; ein eigenes Design brächte nur Optik.
- Die restlichen festen Farben im Prüfdialog (Zeilenhinterlegung „zu prüfen“, Satz-Hinweis) stehen für eigene Zustände
  und bleiben, bis ein Designwert dafür festgelegt ist (UI 3.0, Vorschlag U11).
- Update/Release: nur mit Patricks Freigabe.
