# Performance-Plan 15.12.2026 – Paket 0 (Messbarkeit)

Plan: Claude Doc „Performance-Plan Rohrlaser-Kalkulation“ (Patrick 15.12.2026 „Freigeben wie empfohlen“:
P0 sofort, P1–P8 nach Patricks Messung, nur bitgleiche Wege).

## Messstand vorher (Supportpaket 14.12.2026, PC mit 0.9.690)

| Stelle | Dauer | Bemerkung |
|---|---|---|
| Optimieren, Angebot mit 77 Pos. / 2152 Teilen | 74 s | ohne Abschnitte: lief im Hintergrund-Faden, der Zeitwächter zählte dort nichts |
| Klick OK (Satz) im selben Angebot | 33 s | ohne Abschnitte |
| STEP-Prüfdialog 277 Teile | 55 s | |
| Programmstart | 21–32 s | ohne Aufteilung (Container 6 s) |
| Summen 04.–14.12. | neu laden 336 s, Ergebnisse anzeigen 163 s, Prüfdialog 141 s, Check nach Pause 138 s, Automatik nach Import 120 s | |

Im Container rechnet das Testangebot L (2091 Teile) das Optimieren in 0,47 s. Der Engpass zeigt sich also nur mit
den echten Daten. Deshalb zuerst Messbarkeit.

## Inhalt P0 (0.9.724)

- `tempo.abschnitt` außerhalb des Hauptfadens: äußerster Abschnitt schreibt ab `HINTERGRUND_MIN_S` (1 s) eine
  Zeile `Messung Hintergrund <Name> … | Abschnitte: …`; `tempo.weiter` für Schleifenschritte, `tempo.notieren`.
- `rechnen.optimieren` in Abschnitten (Gruppen, Lieferlängen vorbereiten, Schnittpläne je Profil/Werkstoff,
  Hilfsprozesse, Kontrolle, Lieferlängen und Auswertung). Rechnung unverändert.
- Oberfläche: Abschnitt „Optimieren: auf Hintergrund warten“ (zeigt, ob die Oberfläche trotz Faden steht);
  Staffelpreise im Hintergrund gemessen.
- Programmstart: `tempo.start_marke`/`start_schritte`, Zeile `Programmstart … Schritte: …`.
- Support-Paket mit Haken „Offenes Angebot beilegen“: `rechenprobe.json` (programm/rohrlaser/rechenprobe.py),
  Angebot mit den zum Nachrechnen nötigen Stammdaten, Kundenname ersetzt, private Einstellungen auf Vorgabe,
  Lieferanten/Mailvorlagen nur mit Namen. Selbstprüfung beim Erstellen: Kalkulation live = Kalkulation aus Probe.
- `werkzeuge/rechenprobe.py lauf PROBE AUS.json` rechnet Optimieren, Kalkulation und Maschinenvergleich nach
  (Zeit, CPU, Fingerabdruck, Abschnitte, optional cProfile); `vergleich ALT NEU` = Rückgabe 1 bei anderem
  Fingerabdruck. Das ist die Messgrundlage für P1–P8.
- `werkzeuge/systemcheck.py` hing beim Angebots-PDF: Ablage im nicht beschreibbaren Programmordner, Warnfenster
  wartete offscreen auf einen Klick. Jetzt Ablage im Arbeitsordner; ohne Bediener (`stumm`) Meldung statt Fenster.

## Nächster Schritt

Patrick: nach dem Update langsames Angebot (z. B. 2026-00241) öffnen, Optimieren und OK wie gewohnt, dann
Support-Paket mit Haken „Offenes Angebot beilegen“. Daraus P1 (Optimieren), P2 (OK/neu laden), P5 (Start) usw.,
jeweils mit `werkzeuge/rechenprobe.py vergleich` bitgleich.
