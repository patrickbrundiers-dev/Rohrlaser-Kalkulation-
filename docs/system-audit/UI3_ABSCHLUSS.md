# UI 3.0 – Abschlussbericht (Paket U10, 16./17.12.2026)

Plan: https://claude.ai/artifact/R5tmeUE2TUXusyNjfKv6N7. Freigabe Patrick 16.12.2026 15:46 UTC: „Alles umsetzen nach
Empfehlungen ohne Rückfragen komplett fertigstellen“. Ein Update oder Release ist **nicht** freigegeben.
Berechnungen, Preise, Rundungen, STEP-, Geometrie- und Nesting-Ergebnisse, Datenbank und Server sind in keinem Paket
verändert.

## Pakete

| Paket | PR | Inhalt |
| --- | --- | --- |
| U0–U2 Messbasis, Designsystem, Bausteine | 936 (gemergt 0.9.741) | Fotos/Bildvergleich, Farben vereinheitlicht, Textrollen, Bausteine aktionsleiste, auswahlleiste, entscheiden, formularzeile, AuswahlDelegat |
| U3 Meldungen | 947 | mitteilen/warnen/entscheiden, klare Verben, Anfrage löschen mit Rückgängig |
| U4 Angebot | 958 | Kopfband mit Terminen, Summenzeile, Rechenweg, Ausgabe-Bereich |
| U5 Vorgangslisten | 959 | „Weitere Aktionen“ in Aufträgen/Zukauf, Sammelaktionen im Versand |
| U6 Editoren | 971 | gleiche Kürzel in allen Editoren, Menüband ohne gekürzte Texte, kein zweiter Editorrahmen |
| U7 Einstellungen, Stammdaten | 961 | Formular rechts ab 1400 px, „Nur geänderte Werte“, Markierung geändert/gesperrt |
| U8 Dialoge | 964 | drei Größenklassen, Höhe passt zum Inhalt, Funde Naht/Preisverlauf/Bauteilgenerator/Fracht |
| U9 Bedienung | 965 | Strg+K findet Aufträge, Kürzel-Tabelle (Strg+F1), Rechtsklick in Tabellen |
| U10 Bereinigung | dieser PR | Stylesheets → Textrollen (auch bedingte/mehrfache), Register nachgezogen, Grenzen gesenkt, Bericht |

Vorher/Nachher-Bilder je Paket: Projektordner `ui3-1612/<paket>/`.

## Kennzahlen (test_ui_obergrenzen, Register)

| Kennzahl | 0.9.737 | jetzt | Ziel laut Plan | erreicht |
| --- | --- | --- | --- | --- |
| Feste Farbwerte | 1.111 | 716 | unter 300 | nein |
| Eigene Stylesheets | 227 | 183 | unter 80 | nein |
| Blockierende Meldungsfenster (direkt) | 228 | 59 | unter 90 | ja |
| Dateien mit Detailbereich | 1 | 2 | alle Vorgangslisten | teilweise |
| Fensterregister geprüft/bleibt | 94 von 341 | 101 geprüft + 12 bleibt von 343 | 341 | nein |

### Warum drei Ziele nicht erreicht sind

- **Farben**: 158 der 716 stehen in Dateien, die laut Plan tabu sind (PDF, Staffeln 2.0, Nachkalkulation 2.0) oder
  anderen Threads gehören (STEP-Dialog, STEP-Viewer, Zusatz-Fenster, Angebotsleiste). Von den übrigen 558 sind 466
  Zeichenfarben in 3D, Nesting-Bildern, Skizzen und Diagrammen (z. B. `ansicht3d.py` 138). Diese Farben müssen in
  Hell und Dunkel gleich bleiben. Ein Umzug nach `design.py` senkt nur die Zahl und ändert nichts für den Nutzer.
  Zudem arbeiten Geometrie- und Editor-Thread gerade in diesen Dateien. Deshalb habe ich ihn nicht gemacht.
- **Stylesheets**: Das Werkzeug `stile_zu_rollen.py` stellt jetzt auch bedingte und mehrfache reine Farbangaben um
  (12 weitere). Die restlichen 183 setzen Hintergründe, Rahmen, Abstände oder Schriftgrößen. 26 davon stehen in
  tabuen Dateien, 17 in der Angebotsleiste (Abstimmung mit dem Zusatz-Thread). Für sie braucht es eigene Bausteine
  (Hinweisfläche, Karte, Statuszahl). Das ist ein eigenes Paket.
- **Register**: `dialog_direkt` baut 101 Dialogklassen ohne Befund. 12 Einträge gehören zu den geschützten Plänen und
  stehen auf „bleibt“. Offen sind 230:
  - 74 direkt im Code erzeugte Fenster und 68 Menüstellen. Für sie gibt es keinen automatischen Aufruf, jedes
    braucht einen eigenen Prüfweg (Klickpfad im Rundgang).
  - Dialogklassen, deren Aufbau echte Daten verlangt (z. B. `merk_pfad`, Server).

## Vorschlag für eine Fortsetzung (U11, nur mit Patricks Freigabe)

1. Bausteine Hinweisfläche (`*[flaeche="warn|ok|fehler"]`), Statuszahl, Karte im Stylesheet; damit rund 60
   Stylesheets weg.
2. Klickpfade im Rundgang für die 74 direkt erzeugten Fenster und 68 Menüstellen; dann lässt sich das Register
   automatisch auf „geprüft“ setzen.
3. Zeichenfarben je Modul als benannte, themenfeste Palette in `design.py`. Erst wenn Geometrie- und Editor-Thread
   in `ansicht3d.py`, `skizze_widget.py` und `visualisierung.py` fertig sind.

## Tests

Neu oder erweitert in UI 3.0: test_ui_messbasis, test_ui_designsystem (D3 mit textrolle(None)), test_bausteine_u2,
test_meldungen_u3 (M6), test_angebot_u4, test_vorgangslisten_u5, test_editoren_u6, test_stammdaten_formular_u7,
test_dialoge_u8, test_bedienung_u9, test_ui_obergrenzen (Grenzen 716/183/59, Detailbereich ≥ 2).
