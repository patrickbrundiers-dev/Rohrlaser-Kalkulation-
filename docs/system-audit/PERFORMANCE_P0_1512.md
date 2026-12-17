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

## Messung 16.12.2026 (PC 0.9.728) und P1

Supportpaket 16.12. 08:44 mit Rechenprobe 2026-00241 (78 Pos., 2860 Teile). tempo.log am PC:

| Stelle | Dauer | Teilschritte |
|---|---|---|
| Übernehmen nach STEP (2860 Teile) | 39,6 s | neu laden 20,7 s (Positionen gruppieren 12,0 s), Teile übernehmen 17,0 s |
| Automatik danach | 15,5 s | Optimieren: auf Hintergrund warten 12,1 s (Hintergrund: Hilfsprozesse 4,5, Lieferlängen 3,7, Kontrolle 3,7) |
| Klick Optimieren | 8,3 s | Hintergrund 8,8 s, davon Kontrolle 7,4 s |
| STEP-Prüfdialog 294 Teile | 29,7 s | aufbauen 25,9 s, Gegenprobe Rohr 9,0 s |
| Programmstart | 28 s ohne Warten | Datenbank öffnen 10,1 s, Einstellungen/Menüs/Leisten 9,6 s, Programmteile laden 4,4 s, zuletzt offene Angebote 4,5 s |

„Positionen gruppieren“ dauert am PC 3–12 s auch bei 1–7 Positionen, im Container 0,2 s (Testangebot M): nicht
nachstellbar, deshalb ab 0.9.738 Teilschritte im tempo.log.

Rechenprobe nachgerechnet (Container, kalt): Optimieren 49,4 s, davon Kontrolle (endkontur.kleinster_abstand, n² je
Nachbarpaar) 26,5 s. **P1a (0.9.739):** Zellen je Geometrie nach Querabstand sortiert, Zeile endet, sobald der
Querabstand das bisherige Minimum nicht unterbieten kann. 342/342 Prüfungen der Probe bitgleich, Test 924 Fälle
bitgleich. Optimieren 49,4 s -> 24,2 s, Maschinenvergleich 34,0 s -> 26,9 s; Fingerabdrücke Optimieren
84e6ff773f85d07c, Kalkulation 51253ce771d532d3, Maschinenvergleich 4b9ea7c79322623b unverändert.

Offen: Lieferlängen und Auswertung (laengen_vergleich_gruppe/mischung_planen), Hilfsprozesse (größte Gruppe 2480
Teile), doppeltes Optimieren beim Neuladen mit Staffeln (diagnose.txt 14:49: 3× Optimieren je neu laden auf
2026-00248), Prüfdialog aufbauen, Programmstart.

## P4 (0.9.764): 3D-Gegenprobe vor dem STEP-Prüfdialog

PC 16.12.: „STEP: Gegenprobe Rohr (Prüfdialog)“ 8,3 s bei 11 Teilen, 9,0 s bei 294 Teilen. Nachgemessen mit den 9
Kunden-STEPs der Prüfsammlung (82 Teile, seriell): 11,3 s, davon drei C-Profile je ~7 s (offene Profile: Ausrichten in
16 Lagen, Suche im 12-mm-Umkreis über alle Kandidaten). `_Raster.abstand/naechster` jetzt mit unterer Schranke je
Zelle (Zellwürfel zu Hüllquader), Abbruch sobald keine Strecke näher sein kann, Gleichstand nach Stelle in der
Kandidatenliste wie vorher: alle 82 Ergebnisse, Hinweise und Prüfstatus bitgleich, 11,3 s -> 5,7 s. Offene Profile
zählen beim Verteilen auf Hilfsprozesse 4-fach (vorher erst ab 12 Teilen). Listenaufbau des Dialogs (25,9 s bei 294
Teilen) übernimmt der Thread „STEP-Import-Dialog modernisieren“ (S3, Model/View).

## P2 (0.9.765): Messpunkte für nicht nachstellbare Blockaden

Supportpakete 16.12. ausgewertet: „STEP: Teile übernehmen“ 7,9 s (11 Positionen) bzw. 17 s (294 Teile), „Angebot:
Positionen gruppieren“ 12 s, „Lieferlängen und Auswertung QR 80x80x2“ 7,7 s bei 30 Teilen, alle bei 1,3–2,4 GB
Arbeitsspeicher. Im Testsystem: step.uebernehmen mit denselben 82 Kunden-Teilen 0,2 s, Gruppieren 0,2 s, Lieferlängen
der ganzen Probe 1,3 s. Das doppelte Optimieren beim Neuladen mit Staffeln (diagnose 14:49) kostet zusammen unter
1 s (3 × 0,05 s je Neuladen) und ist kein lohnendes Ziel. Rechenprobe 2026-00241 auf main 0.9.764: Optimieren 7,4 s,
Fingerabdruck 84e6ff773f85d07c unverändert.

Verdacht: Pythons Speicherbereinigung (gc, 2. Generation) hält bei großem Speicher alle Fäden an, auch den Hilfsfaden
des Wächters; das passt zu Blockaden ohne erkennbare Ursache. Im Testsystem (99.000 Objekte) 10 volle Bereinigungen je
Rechenprobe, zusammen 0,5 s. Darum jetzt gemessen statt geändert:
- tempo: gc.callbacks zählt jede Bereinigung; Eintrag „Speicherbereinigung: N× X s (längste Y s)“, auch in
  „Messung Hintergrund …“.
- Teilschritte in „STEP: Teile übernehmen“ (Positionen bilden, Profile anlegen, Zukaufartikel anlegen) und in
  „Lieferlängen und Auswertung“ (Lieferlängen vergleichen, wenige Belegungen, Vergleich von Hand/ohne Drehung/Wenden).

Nächster Schritt: Supportpaket nach dem nächsten Sammel-Update; bestätigt sich die Bereinigung, gc.freeze() nach dem
Laden großer, dauerhafter Daten bzw. höhere Schwelle (ändert keine Rechnung), sonst der benannte Teilschritt.

### P2b: Endabfall ohne Innenkonturen (Supportpaket 17.12.2026)

Supportpaket 17.12. 17:45 (PC 0.9.753, Rechenmerker ab 13:04 wegen vollem Datenträger aus): Angebot 2026-00260, 6
Positionen/11 Teile, „Angebot: Positionstabelle rechnen“ 13,9 s. Rechenprobe 2026-00260 im Container: Kalkulation
3,3 s, davon 2,8 s zeit_zusatz.ende_abfall -> rohr3d.netz mit allen Innenkonturen (mantel_loch, innen_gemessen), obwohl
nur die Endlinien gebraucht werden. Jetzt Netz ohne Innenkonturen (Konturen mit Mündung bleiben, sie formen das Ende):
Endlinien 49/49 Teile mit Sonderende gleich (beide Rechenproben, Test-STEPs, Kunden-STEPs), Kalkulation 2026-00260
3,3 -> 1,1 s (dd4c32e091f75a2f), 2026-00241 3,4 -> 1,7 s (51253ce771d532d3), Fingerabdrücke unverändert.
Offen aus dem Paket: Programmstart 80 s (Menüs 24,7 s, zuletzt offene Angebote 25,6 s), Schneidweg-Fenster 12,2 s.

### P5a: Programmstart (Supportpaket 17.12.2026)

PC 17.12. 17:35 nach dem Update: Programmstart 80 s ohne Warten, davon „Hauptfenster: Einstellungen, Menüs, Leisten“
24,7 s (16.12.: 9,6 s), „Zuletzt offene Angebote öffnen“ 25,6 s. Im Testsystem Hauptfenster 3,2 s, der Schritt 2,1 s;
das Hauptfenster setzte sein zentrales Widget erst auf die Reiter und nahm es in einfach_seite.einrichten wieder ab
(Stapel Experte/Einfach): jeder Wechsel wendet alle Stile auf den ganzen Baum neu an (0,38 + 0,21 + 0,41 s). Jetzt
setzt nur einfach_seite.einrichten das zentrale Widget: Hauptfenster 3,2 -> 2,7 s, Oberfläche gleich (Tests Bedienmodus,
Layout-Rundgang, Fensterregister, Lesemodus, Dunkelmodus grün). Der Schritt hat jetzt sechs Teilschritte, damit das
nächste Supportpaket zeigt, welcher Teil am PC so lange braucht.
